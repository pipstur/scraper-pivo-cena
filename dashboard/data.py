"""Derived views over one day's prices (pure pandas, no Streamlit)."""

from __future__ import annotations

import re

import pandas as pd

from database.supabase_backend import shop_display_name

MULTIPACK_PATTERN = re.compile(r"\d+\s*[xX]\s*\d")

SIZE_SMALL = "do 0,33 l"
SIZE_MEDIUM = "0,4–0,5 l"
SIZE_LARGE = "1 l i više"
SIZE_PACK = "Paketi"
SIZES = [SIZE_SMALL, SIZE_MEDIUM, SIZE_LARGE, SIZE_PACK]


def size_category(name: str, volume_liters: float | None) -> str | None:
    if MULTIPACK_PATTERN.search(name):
        return SIZE_PACK
    if volume_liters is None or pd.isna(volume_liters):
        return None
    if volume_liters <= 0.35:
        return SIZE_SMALL
    if volume_liters <= 0.6:
        return SIZE_MEDIUM
    return SIZE_LARGE


def summarize_day(day: pd.DataFrame, previous_day: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per beer: best price, where, price per liter, change vs previous day.

    Columns: product_id, slug, name, image_url, volume_liters, size, best_price,
    best_shops (list of display names), n_shops, max_price, max_shop, promo,
    discount, price_per_liter, change_pct (None when there's no previous price).
    """
    if day.empty:
        return pd.DataFrame()

    min_price = day.groupby("product_id")["price"].transform("min")
    at_best = day[day["price"] == min_price]

    best = at_best.groupby("product_id").agg(
        best_price=("price", "min"),
        best_shops=("shop", lambda s: sorted({shop_display_name(x) for x in s})),
        promo=("promo", "any"),
    )
    spread = day.groupby("product_id").agg(
        n_shops=("shop", "nunique"),
        max_price=("price", "max"),
    )
    priciest = day.loc[day.groupby("product_id")["price"].idxmax(), ["product_id", "shop"]]
    spread["max_shop"] = priciest.set_index("product_id")["shop"].map(shop_display_name)
    info = day.drop_duplicates("product_id").set_index("product_id")[
        ["slug", "name", "image_url", "volume_liters", "discount"]
    ]

    out = info.join(best).join(spread).reset_index()
    out["size"] = [size_category(n, v) for n, v in zip(out["name"], out["volume_liters"])]
    out["price_per_liter"] = out["best_price"] / out["volume_liters"]

    out["change_pct"] = None
    if previous_day is not None and not previous_day.empty:
        previous_best = previous_day.groupby("product_id")["price"].min()
        prev = out["product_id"].map(previous_best)
        out["change_pct"] = (out["best_price"] - prev) / prev * 100

    return out.sort_values("best_price").reset_index(drop=True)


def chain_stats(day: pd.DataFrame) -> pd.DataFrame:
    """One row per chain for one day.

    price_index: average of (chain price / median price across chains) for the
    beers the chain sells, x100. 100 = typical price, 95 = 5% cheaper.
    Only beers sold in at least 3 chains count toward the index.
    """
    if day.empty:
        return pd.DataFrame()

    df = day.copy()
    df["n_shops"] = df.groupby("product_id")["shop"].transform("nunique")
    df["median"] = df.groupby("product_id")["price"].transform("median")
    df["is_cheapest"] = df["price"] == df.groupby("product_id")["price"].transform("min")
    df["ratio"] = df["price"] / df["median"]

    stats = df.groupby("shop").agg(
        n_products=("product_id", "nunique"),
        n_cheapest=("is_cheapest", "sum"),
        n_promo=("promo", "sum"),
    )
    stats["price_index"] = df[df["n_shops"] >= 3].groupby("shop")["ratio"].mean() * 100
    stats = stats.reset_index()
    stats["name"] = stats["shop"].apply(shop_display_name)
    return stats.sort_values("price_index", na_position="last").reset_index(drop=True)
