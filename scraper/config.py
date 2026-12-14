from pathlib import Path

BASE_URL = "https://cenoteka.rs/pivo/"
PAGE_URL_TEMPLATE = "https://cenoteka.rs/pivo/p/{page}/"

DATABASE_PATH = Path("beer_prices.db")

REQUEST_DELAY = 3.0
REQUEST_TIMEOUT = 20

MAX_PAGES = 60
MAX_RATE_LIMIT_RETRIES = 6
BASE_BACKOFF = 20

HEADERS = {
    "User-Agent": ("Mozilla/5.0 " "(compatible; BeerPriceTracker/1.0; personal-use-scraper)"),
    "Accept-Language": "sr,en;q=0.8",
}
