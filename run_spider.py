#!/usr/bin/env python3
import argparse
import json
import sys
import time
from pathlib import Path

import redis

from rent_crawler.settings import REDIS_START_URLS_KEY, REDIS_URL

# Define a mapping of keywords to JSON files
keyword_to_params = {
    "vr": "viva_real",
    "zap": "zap",
    "qa": "quinto_andar",
    "olx": "olx",
}


def main():
    # Parse command-line arguments
    parser = argparse.ArgumentParser(description="Read JSON data from a file and save it to a Redis key.")
    parser.add_argument("keyword", choices=keyword_to_params.keys(), help="Keyword to select JSON file")
    parser.add_argument("--config", type=Path, help="Use a custom request JSON file.")
    parser.add_argument("--every-minutes", type=int, help="Repeat an authorized custom search at this interval.")
    args = parser.parse_args()
    if args.keyword == "olx" and not args.config:
        parser.error("OLX requires --config for an authorized listings feed.")
    if args.every_minutes is not None and (not args.config or args.every_minutes <= 0):
        parser.error("--every-minutes needs a positive interval and a custom --config.")

    spider = keyword_to_params[args.keyword]
    config_path = args.config or Path(__file__).resolve().parent / "data" / f"{spider}.json"
    redis_key = REDIS_START_URLS_KEY % {"name": spider}

    try:
        with config_path.open(encoding="utf-8") as json_file:
            request_data = json.load(json_file)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Could not read {config_path}: {exc}\n")

    try:
        with redis.Redis.from_url(REDIS_URL, socket_timeout=5) as redis_client:
            payload = json.dumps(request_data)
            while True:
                try:
                    if args.every_minutes is None or not redis_client.llen(redis_key):
                        redis_client.rpush(redis_key, payload)
                        print(f"Request data saved to '{redis_key}' in Redis.", flush=True)
                except redis.RedisError as exc:
                    if args.every_minutes is None:
                        raise
                    print(f"Redis error: {type(exc).__name__}. Will retry.", file=sys.stderr, flush=True)
                if args.every_minutes is None:
                    break
                time.sleep(args.every_minutes * 60)
    except (redis.RedisError, ValueError) as exc:
        parser.exit(1, f"Could not queue {spider} in Redis ({type(exc).__name__}). Check the connection settings.\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
