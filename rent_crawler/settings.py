# -*- coding: utf-8 -*-
from os import environ
from urllib.parse import quote

BOT_NAME = "rent_crawler"

SPIDER_MODULES = ["rent_crawler.spiders"]
NEWSPIDER_MODULE = "rent_crawler.spiders"

CONCURRENT_REQUESTS_PER_DOMAIN = 2
# The VivaReal and ZAP search URLs include long field lists.
URLLENGTH_LIMIT = 4096

AUTOTHROTTLE_ENABLED = True
AUTOTHROTTLE_START_DELAY = 1
AUTOTHROTTLE_MAX_DELAY = 3
AUTOTHROTTLE_DEBUG = False

COOKIES_ENABLED = True
DOWNLOAD_VERIFY_CERTIFICATES = True
TELNETCONSOLE_ENABLED = False
REMOTE_CONTROL_ENABLED = False

SCHEDULER = "scrapy_redis.scheduler.Scheduler"
DUPEFILTER_CLASS = "rent_crawler.dupefilter.RedisDupeFilter"
DUPEFILTER_DEBUG = True
SCHEDULER_QUEUE_CLASS = 'scrapy_redis.queue.PriorityQueue'
SCHEDULER_PERSIST = True

ITEM_PIPELINES = {
    "rent_crawler.pipelines.RentItemPipeline": 100,
}

mongo_username = quote(environ.get("MONGO_INITDB_ROOT_USERNAME", "root"), safe="")
mongo_password = quote(environ.get("MONGO_INITDB_ROOT_PASSWORD", ""), safe="")
mongo_uri = "mongodb://127.0.0.1:27017"
if mongo_password:
    mongo_uri = f"mongodb://{mongo_username}:{mongo_password}@127.0.0.1:27017/?authSource=admin"
MONGODB_URI = environ.get("MONGODB_URI") or mongo_uri
MONGODB_DATABASE = environ.get("MONGO_INITDB_DATABASE", "rent")
MONGODB_UNIQUE_KEY = 'code'

redis_password = quote(environ.get("REDIS_PASSWORD", ""), safe="")
redis_auth = f":{redis_password}@" if redis_password else ""
REDIS_URL = environ.get("REDIS_URL") or f"redis://{redis_auth}127.0.0.1:6379/0"
REDIS_START_URLS_KEY = '%(name)s:start_urls'

LOG_FORMATTER = "rent_crawler.loggers.SpiderLogFormatter"
LOG_STDOUT = True
LOG_LEVEL = 'DEBUG'

FEED_EXPORT_ENCODING = 'utf-8'

EXTENSIONS = {
    'rent_crawler.extensions.RedisStatsExporter': 500,
}
