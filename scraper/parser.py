"""
HTML parsing for cenoteka.rs.

The site uses CSS modules, so class names look like
'ComponentName-module__HASH__suffix'. The hash changes on every site build,
so we match on component name + semantic suffix and ignore the hash.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from scraper.config import MAX_REASONABLE_PRICE, MIN_REASONABLE_PRICE, SITE_ROOT
from scraper.models import Price, Product

SHOP_SLUG_PATTERN = re.compile(r"shop-([a-z0-9]+)-")
MULTIPACK_VOLUME_PATTERN = re.compile(r"(\d+)\s*[xX]\s*(\d+(?:[.,]\d+)?)\s*(ml|l)\b")
SINGLE_VOLUME_PATTERN = re.compile(r"(\d+(?:[.,]\d+)?)\s*(ml|l)\b")


def parse_listing_products(html: str) -> list[Product]:
    """Phase 1: parse a /pivo/ listing page into products.

    Only slug/name/url/image/discount come from here -- prices always come
    from each product's own detail page in phase 2.
    """
    soup = BeautifulSoup(html, "html.parser")
    products: list[Product] = []

    cards = [
        tag
        for tag in soup.find_all("article")
        if _has_class_ending_with(tag, "__card", "ProductCompareCard")
    ]

    for card in cards:
        name_link = _first(card.find_all("a"), "__name", "ProductCompareCard")
        if name_link is None:
            continue

        url = urljoin(SITE_ROOT, name_link["href"])

        name_span = _first(name_link.find_all("span"), "__nameText")
        name = name_span.get_text(strip=True) if name_span else name_link.get_text(strip=True)

        image_url = None
        image_wrap = _first(card.find_all("a"), "__imageWrap")
        if image_wrap is not None:
            image = image_wrap.find("img")
            if image is not None:
                image_url = urljoin(SITE_ROOT, image.get("src"))

        discount_span = _first(card.find_all("span"), "__discount")

        products.append(
            Product(
                slug=url.rstrip("/").split("/")[-1],
                name=name,
                url=url,
                image_url=image_url,
                discount=discount_span.get_text(strip=True) if discount_span else None,
            )
        )

    return products


def parse_detail_prices(html: str) -> list[Price]:
    """
    Phase 2: parse a product's own page for its full price comparison table.

    Markup:
        <div class="ShopPriceTable-module__pmKFJa__table">
          <div class="ShopPriceTable-module__pmKFJa__row">
            <span class="...__shop"><img alt="Mega Maxi" src="...shop-tempo-...png"></span>
            <span class="...__right"><span class="...__price ...__best">82,99</span></span>
          </div>
          ...
        </div>
    """
    soup = BeautifulSoup(html, "html.parser")

    container = _first(soup.find_all("div"), "__table", "ShopPriceTable")
    if container is None:
        return []

    rows = [
        div
        for div in container.find_all("div", recursive=False)
        if _has_class_ending_with(div, "__row", "ShopPriceTable")
    ]

    # Defensive fallback
    if not rows:
        rows = [
            div
            for div in container.find_all("div", recursive=True)
            if _has_class_ending_with(div, "__row", "ShopPriceTable")
        ]
        if rows:
            print("    ! price rows were nested deeper than expected -- used recursive fallback")

    prices: list[Price] = []
    for row in rows:
        price = _parse_price_row(row)
        if price is not None:
            prices.append(price)

    return prices


def parse_volume_liters(name: str) -> float | None:
    """
    Extract total volume in liters from a product name, e.g.:
      'LAV 0,5l' -> 0.5
      'TUBORG pivo staklo 0,0% 330ml' -> 0.33
      'Pivo KABINET ... 4x0,33l' -> 1.32 (multipack)
    Returns None if no volume pattern is found.
    """
    match = MULTIPACK_VOLUME_PATTERN.search(name)
    if match:
        count = int(match.group(1))
        liters = _to_liters(match.group(2), match.group(3))
        return round(count * liters, 4)

    match = SINGLE_VOLUME_PATTERN.search(name)
    if match:
        return round(_to_liters(match.group(1), match.group(2)), 4)

    return None


def parse_price(text: str) -> float | None:
    """'1.110,99 RSD' -> 1110.99"""
    cleaned = text.replace("RSD", "").strip().replace(".", "").replace(",", ".")

    try:
        return float(cleaned)
    except ValueError:
        return None


def _parse_price_row(row: Tag) -> Price | None:
    """Extract one shop's price from a ShopPriceTable row.

    Price normally lives in a <span class="...__price">. On promo rows the
    visible price instead lives inside a <button class="PromoTip...__trigger">
    (it opens a tooltip). The span is only accepted if it actually parses --
    an empty/hidden __price span (e.g. an a11y duplicate) must not block us
    from falling through to the promo button.
    """
    shop_image = row.find("img")

    price = None
    price_element = None
    is_promo = False

    for span in row.find_all("span"):
        if _has_class_ending_with(span, "__price"):
            candidate = parse_price(span.get_text(strip=True))
            if candidate is not None:
                price, price_element = candidate, span
                break

    if price is None:
        button = _first(row.find_all("button"), "__trigger", "PromoTip")
        if button is not None:
            price = parse_price(button.get_text(strip=True))
            price_element = button
            is_promo = price is not None

    if shop_image is None or price is None:
        return None

    if not (MIN_REASONABLE_PRICE <= price <= MAX_REASONABLE_PRICE):
        print(f"    ! skipping implausible price {price} RSD (outside sane range)")
        return None

    classes = price_element.get("class", [])

    return Price(
        shop=_shop_slug(shop_image),
        price=price,
        cheapest=any(c.endswith("__best") for c in classes),
        promo=is_promo,
    )


def _shop_slug(image: Tag) -> str:
    """
    Shop image filenames always look like '...shop-{slug}-{hash}.png'. We use
    that instead of the alt text because alt text is inconsistent between
    pages (listing page uses 'tempo', detail page uses 'Mega Maxi' for the
    same shop).
    """
    for attribute in ("src", "srcset"):
        value = image.get(attribute, "")
        match = SHOP_SLUG_PATTERN.search(value)
        if match:
            return match.group(1)

    return (image.get("alt") or "").strip().lower().replace(" ", "-")


def _has_class_ending_with(tag: Tag, suffix: str, prefix: str | None = None) -> bool:
    """True if `tag` has a class like 'ComponentName-module__HASH__suffix'."""
    for class_name in tag.get("class") or []:
        if not class_name.endswith(suffix):
            continue
        if prefix is None or class_name.startswith(prefix):
            return True
    return False


def _first(tags, suffix: str, prefix: str | None = None) -> Tag | None:
    """First tag whose class matches `prefix...suffix`, or None."""
    return next((tag for tag in tags if _has_class_ending_with(tag, suffix, prefix)), None)


def _to_liters(value: str, unit: str) -> float:
    amount = float(value.replace(",", "."))
    return amount / 1000 if unit == "ml" else amount
