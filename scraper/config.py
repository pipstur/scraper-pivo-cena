from pathlib import Path

SITE_ROOT = "https://cenoteka.rs"
BASE_URL = "https://cenoteka.rs/pivo/"
PAGE_URL_TEMPLATE = "https://cenoteka.rs/pivo/p/{page}/"

# Resolved against the project root so the scraper works from any cwd.
DATABASE_PATH = Path(__file__).resolve().parent.parent / "beer_prices.db"

REQUEST_DELAY = 3.0
REQUEST_TIMEOUT = 20

MAX_PAGES = 60
MAX_RATE_LIMIT_RETRIES = 6
BASE_BACKOFF = 20

# Data quality guardrails
MIN_EXPECTED_PRODUCTS = 100  # if the listing scrape finds fewer than this, something's
# probably broken (site changed, we got blocked, etc.)
# abort rather than silently writing a half-empty day.
MIN_REASONABLE_PRICE = 10.0  # RSD. A parsed price outside this range is almost
MAX_REASONABLE_PRICE = 3000.0  # certainly a parsing bug, not a real beer price.
MAX_SKIP_RATIO_FOR_OK = 0.1  # more skipped products than this marks the run "partial"

HEADERS = {
    "User-Agent": ("Mozilla/5.0 " "(compatible; BeerPriceTracker/1.0; personal-use-scraper)"),
    "Accept-Language": "sr,en;q=0.8",
}
