import json
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

import scrapy
from scrapy_redis.spiders import RedisSpider


def https_host(url):
    if not isinstance(url, str):
        return None
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if parsed.scheme == "https" and parsed.username is None and parsed.password is None:
        return parsed.hostname
    return None


def positive_number(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if result.is_finite() and result > 0:
        return result
    return None


class OlxSpider(RedisSpider):
    """Read a snapshot of rentals from an authorized OLX listings feed."""

    name = "olx"
    custom_settings = {"CONCURRENT_REQUESTS_PER_DOMAIN": 1}

    async def start(self):
        for request in self.next_requests():
            yield request

    def make_request_from_data(self, data):
        job = json.loads(data)
        request = job["data"]
        url = request.get("url")
        if not https_host(url):
            raise ValueError("The OLX feed must use an HTTPS URL without embedded credentials.")
        return scrapy.Request(
            url=url, headers=request.get("headers"), callback=self.parse, dont_filter=True,
        )

    def parse(self, response, **kwargs):
        document = response.json()
        listings = document.get("listings") if isinstance(document, dict) else None
        if not isinstance(listings, list):
            raise ValueError("The OLX feed must contain a listings array.")

        for listing in listings:
            item = self.parse_listing(listing)
            if item is not None:
                yield item
            else:
                self.crawler.stats.inc_value("olx/invalid_listings")

    @staticmethod
    def parse_listing(listing):
        if not isinstance(listing, dict):
            return None
        code = listing.get("id")
        url = listing.get("url")
        host = https_host(url)
        city = listing.get("city")
        neighborhood = listing.get("neighborhood")
        property_type = listing.get("property_type")
        if (
            type(code) not in (str, int) or not str(code).strip()
            or not host or not (host == "olx.com.br" or host.endswith(".olx.com.br"))
            or not all(isinstance(field, str) and field.strip() for field in (city, neighborhood, property_type))
        ):
            return None

        area = positive_number(listing.get("area_m2"))
        rent = positive_number(listing.get("monthly_rent_brl"))
        total = positive_number(listing.get("monthly_total_brl"))
        if area is None or rent is None:
            return None
        prices = {"rent": str(rent)}
        if total is not None and total >= rent:
            prices["total"] = str(total)

        item = {
            "code": str(code).strip(),
            "url": url,
            "address": {"city": city.strip(), "neighbourhood": neighborhood.strip()},
            "details": {"type": property_type.strip(), "area": str(area)},
            "prices": prices,
        }
        publication = listing.get("published_at")
        if isinstance(publication, str):
            item["published_at"] = publication
        return item
