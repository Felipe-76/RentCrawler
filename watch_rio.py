#!/usr/bin/env python3
import argparse
import math
import re
import subprocess
import sys
import time
import unicodedata
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, PyMongoError

from rent_crawler.settings import MONGODB_DATABASE, MONGODB_URI

NEIGHBORHOODS = {
    "botafogo", "copacabana", "flamengo", "gavea", "horto", "ipanema",
    "jardim botanico", "leblon", "leme", "urca",
}
SOURCES = ("quinto_andar", "viva_real", "zap", "olx")
RESIDENTIAL_TYPES = {
    "apartment", "apartamento", "casa", "condominium", "country_house",
    "cobertura", "flat", "home", "house", "kitnet", "loft", "penthouse",
    "studio", "two_story_house", "village_house",
}
FIELDS = ("address.city", "address.neighbourhood", "code", "details.area", "details.type",
          "prices", "published_at", "text_details.for_rent",
          "text_details.publication_date.first", "first_seen_at", "url")


def normalize(value):
    folded = unicodedata.normalize("NFKD", str(value or "").casefold())
    return " ".join("".join(char for char in folded if not unicodedata.combining(char)).split())


def number(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return result if result.is_finite() and result >= 0 else None


def monthly_total(listing):
    prices = listing.get("prices")
    if isinstance(prices, dict):
        if (listing.get("text_details") or {}).get("for_rent") is False:
            return None
        rent = number(prices.get("rent"))
        total = number(prices.get("total"))
        return total if rent and total is not None and total >= rent else None
    if isinstance(prices, list):
        for price in prices:
            if normalize(price.get("type")) != "rental":
                continue
            rent, condo, annual_tax = (number(price.get(key)) for key in ("rent", "condominium", "iptu"))
            if rent and condo is not None and annual_tax is not None:
                return rent + condo + annual_tax / 12
    return None


def timestamp(value):
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return None
    if isinstance(value, datetime):
        return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    return None


def match(listing, now, max_age, min_area, max_total):
    address = listing.get("address") or {}
    neighborhood = normalize(address.get("neighbourhood"))
    if neighborhood == "horto florestal":
        neighborhood = "horto"
    if normalize(address.get("city")) != "rio de janeiro" or neighborhood not in NEIGHBORHOODS:
        return None
    details = listing.get("details") or {}
    if normalize(details.get("type")) not in RESIDENTIAL_TYPES:
        return None
    area = number(details.get("area"))
    total = monthly_total(listing)
    if area is None or area < min_area or total is None or not 0 < total < max_total:
        return None
    publication = (listing.get("text_details") or {}).get("publication_date") or {}
    published = timestamp(listing.get("published_at") or publication.get("first"))
    seen = timestamp(listing.get("first_seen_at"))
    freshness = published or seen
    if freshness is None or not now - max_age <= freshness <= now:
        return None
    url = listing.get("url") or ""
    if not isinstance(url, str) or re.search(r"[\x00-\x20\x7f]", url):
        return None
    try:
        link = urlsplit(url)
    except ValueError:
        return None
    if link.scheme != "https" or not link.hostname or not listing.get("code"):
        return None
    return {
        "neighborhood": neighborhood,
        "monthly_brl": f"{total:.2f}",
        "area_m2": str(area),
        "date": freshness,
        "date_type": "published" if published else "first seen",
        "url": url,
    }


def check(database, args):
    now = datetime.now(UTC)
    age = timedelta(hours=args.max_age_hours)
    query = {
        "address.city": {"$regex": "^Rio de Janeiro$", "$options": "i"},
        "scrapped_at": {"$gte": now - age},
    }
    matches = []
    for source in SOURCES:
        for listing in database[source].find(query, FIELDS):
            result = match(listing, now, age, args.min_area_m2, args.max_total_brl)
            if result:
                matches.append((source, str(listing["code"]), result))
    matches.sort(key=lambda entry: entry[2]["date"], reverse=True)

    for source, code, result in matches:
        alert_id = f"{source}:{code}"
        try:
            outcome = database.rio_alerts.update_one(
                {"_id": alert_id},
                {"$setOnInsert": {"source": source, "code": code, **result, "alerted_at": now}},
                upsert=True,
            )
        except DuplicateKeyError:
            continue
        if outcome.upserted_id is None:
            continue
        message = f'{result["neighborhood"].title()} · R$ {result["monthly_brl"]}/mês · {result["area_m2"]} m²'
        print(f'{message} · {result["date_type"]} {result["date"].isoformat()} · {result["url"]}', flush=True)
        if args.mac_notification:
            command = [
                "/usr/bin/osascript", "-e", "on run argv",
                "-e", 'display notification (item 1 of argv) with title "RentCrawler Rio"',
                "-e", "end run", message,
            ]
            try:
                subprocess.run(command, check=True, timeout=5)
            except (OSError, subprocess.SubprocessError) as exc:
                print(f"Desktop notification failed: {exc}", file=sys.stderr, flush=True)


def main():
    parser = argparse.ArgumentParser(description="Alert on recent Zona Sul rental listings saved in MongoDB.")
    parser.add_argument("--min-area-m2", type=number, default=Decimal("40"))
    parser.add_argument("--max-total-brl", type=number, default=Decimal("5400"))
    parser.add_argument("--max-age-hours", type=float, default=4)
    parser.add_argument("--interval-seconds", type=int, default=20)
    parser.add_argument("--mac-notification", action="store_true")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if not all(
        value is not None and value > 0 for value in (args.min_area_m2, args.max_total_brl)
    ) or not math.isfinite(args.max_age_hours) or args.max_age_hours <= 0 or args.interval_seconds <= 0:
        parser.error("Area, budget, alert age and polling interval must be positive and finite.")
    if args.mac_notification and sys.platform != "darwin":
        parser.error("--mac-notification requires macOS.")

    try:
        with MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000) as client:
            while True:
                try:
                    check(client[MONGODB_DATABASE], args)
                except PyMongoError as exc:
                    if args.once:
                        parser.exit(1, f"MongoDB error: {type(exc).__name__}\n")
                    print(f"MongoDB error: {type(exc).__name__}. Will retry.", file=sys.stderr, flush=True)
                if args.once:
                    break
                time.sleep(args.interval_seconds)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
