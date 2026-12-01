from rent_crawler.spiders import BaseVrZapSpider


class ZapSpider(BaseVrZapSpider):
    name = 'zap'
    site_url = 'https://www.zapimoveis.com.br'
    custom_settings = {
        'CONCURRENT_REQUESTS_PER_DOMAIN': 1,
        'DOWNLOAD_DELAY': 5,
        'RETRY_ENABLED': False
    }
