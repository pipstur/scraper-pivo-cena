"""
Daily scraper for beer prices on cenoteka.rs

What it does:
  - Phase 1: walks every listing page (/pivo/, /pivo/p/2/, ...) to discover
    every product's slug/name/url/image/discount.
  - Phase 2: visits each product's OWN page (/p/{slug}/) to read its full
    price comparison table -- this is where ALL shops show up, including
    the ones the listing page hides behind "+N prodavnice". Products whose
    detail page fails to fetch/parse are skipped for today and retried on
    the next run.
  - Saves everything into beer_prices.db, one row per (product, shop, date).

Usage:
    python -m scraper
"""

import sqlite3
import sys
import time
from datetime import date, datetime, timezone

from scraper.client import CenotekaClient
from scraper.config import (
    DATABASE_PATH,
    MAX_PAGES,
    MAX_SKIP_RATIO_FOR_OK,
    MIN_EXPECTED_PRODUCTS,
    REQUEST_DELAY,
)
from scraper.db import finish_run, init_db, start_run, upsert_price, upsert_product
from scraper.models import Product
from scraper.parser import parse_detail_prices, parse_listing_products


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def discover_products(client: CenotekaClient) -> dict[str, Product]:
    """Phase 1: discover every product from the listing pages."""
    all_products: dict[str, Product] = {}

    for page in range(1, MAX_PAGES + 1):
        url = client.listing_url(page)
        print(f"[listing] page {page} ({url}) ...")
        html = client.fetch(url)
        if html is None:
            print("  no more pages (or fetch failed). Stopping listing phase.")
            break

        products = parse_listing_products(html)
        if not products:
            print("  no products found on this page. Stopping listing phase.")
            break

        for product in products:
            all_products[product.slug] = product
        print(f"  -> {len(products)} products on this page ({len(all_products)} total so far).")

        time.sleep(REQUEST_DELAY)

    return all_products


def main() -> int:
    today = date.today().isoformat()

    client = CenotekaClient()
    conn = sqlite3.connect(DATABASE_PATH)
    init_db(conn)
    run_id = start_run(conn, today, _now())

    all_products = discover_products(client)

    # Health check: if we found way fewer products than expected, something's
    # probably broken (site layout changed, we got blocked, etc). Abort
    # rather than silently overwrite good historical data with a bad day.
    if len(all_products) < MIN_EXPECTED_PRODUCTS:
        print(
            f"\n! Only found {len(all_products)} products, expected at least "
            f"{MIN_EXPECTED_PRODUCTS}. Something looks wrong (site layout change? "
            f"blocked?). Aborting WITHOUT writing any price data for {today}.\n"
        )
        finish_run(
            conn,
            run_id,
            _now(),
            products_discovered=len(all_products),
            products_skipped=None,
            price_rows_recorded=0,
            status="failed",
        )
        conn.close()
        return 1

    print(f"\nDiscovered {len(all_products)} products. Fetching full price details for each...\n")

    # Phase 2: visit each product's own page for the complete price list.
    total_price_rows = 0
    skipped_count = 0

    for i, (slug, product) in enumerate(all_products.items(), start=1):
        print(f"[detail {i}/{len(all_products)}] {slug} ...")
        html = client.fetch(product.url)

        prices = parse_detail_prices(html) if html is not None else []

        if not prices:
            skipped_count += 1
            print("  ! no prices found (fetch or parse failed) -- skipping for today")
            time.sleep(REQUEST_DELAY)
            continue

        print(f"  -> {len(prices)} shops")

        scraped_at = _now()
        product_id = upsert_product(conn, product)
        for price in prices:
            upsert_price(conn, product_id, price, product.discount, today, scraped_at)
            total_price_rows += 1

        conn.commit()
        time.sleep(REQUEST_DELAY)

    skip_ratio = skipped_count / len(all_products)
    status = "ok" if skip_ratio < MAX_SKIP_RATIO_FOR_OK else "partial"

    finish_run(
        conn,
        run_id,
        _now(),
        products_discovered=len(all_products),
        products_skipped=skipped_count,
        price_rows_recorded=total_price_rows,
        status=status,
    )
    conn.close()
    print(
        f"\nDone ({status}). {len(all_products)} products discovered, {total_price_rows} price "
        f"points recorded for {today}. ({skipped_count} products skipped today because their "
        f"detail page didn't fetch or parse -- they'll be retried on the next run.)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
