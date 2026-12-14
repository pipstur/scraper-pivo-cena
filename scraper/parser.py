from __future__ import annotations

import re

from bs4 import BeautifulSoup, Tag

from scraper.models import Price, Product

SHOP_SLUG_PATTERN = re.compile(r"shop-([a-z0-9]+)-")


def parse_listing_products(html: str) -> list[Product]:
    """Extract all products from a listing page."""
    soup = BeautifulSoup(html, "html.parser")
    products: list[Product] = []

    for card in soup.select("div.product_wrap"):
        info = card.select_one("div.product_info a")
        if info is None:
            continue

        url = info["href"]

        image = card.select_one("a.product_image img")
        discount = card.select_one(".product_savings span")

        products.append(
            Product(
                slug=url.rstrip("/").split("/")[-1],
                name=info.get_text(strip=True),
                url=url,
                image_url=image.get("src") if image else None,
                discount=discount.get_text(strip=True) if discount else None,
            )
        )

    return products


def parse_detail_prices(html: str) -> list[Price]:
    """Extract all shop prices from a product detail page."""
    soup = BeautifulSoup(html, "html.parser")

    container = soup.select_one("div.prices_offline_col")
    if container is None:
        return []

    prices: list[Price] = []

    for row in container.find_all("div", class_="row", recursive=False):
        price = _parse_price_row(row)
        if price is not None:
            prices.append(price)

    return prices


def _parse_price_row(row: Tag) -> Price | None:
    shop_image = row.find("img")
    price_div = row.find("div", class_="product_price")

    if shop_image is None or price_div is None:
        return None

    price = _parse_price(price_div.get_text(strip=True))
    if price is None:
        return None

    classes = price_div.get("class", [])

    return Price(
        shop=_shop_slug(shop_image),
        price=price,
        cheapest="cheapest" in classes,
        promo="promo_price" in classes,
    )


def _parse_price(text: str) -> float | None:
    cleaned = text.replace("RSD", "").strip().replace(".", "").replace(",", ".")

    try:
        return float(cleaned)
    except ValueError:
        return None


def _shop_slug(image: Tag) -> str:
    for attribute in ("src", "srcset"):
        value = image.get(attribute, "")
        match = SHOP_SLUG_PATTERN.search(value)
        if match:
            return match.group(1)

    return image.get("alt", "").strip().lower().replace(" ", "-")
