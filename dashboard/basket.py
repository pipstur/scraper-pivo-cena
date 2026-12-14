"""
The shopping list ("Moja korpa"): which beers and how many.

It lives in the session and, so it survives full page loads (our links are
plain <a> tags), refreshes and shared links, in the URL as
?k=lav-05l:6,jelen-limenka-033l:4.
"""

from __future__ import annotations

from itertools import combinations

import pandas as pd
import streamlit as st

from database.supabase_backend import shop_display_name

URL_KEY = "k"
MAX_QUANTITY = 99


def parse(text: str) -> dict[str, int]:
    """'lav-05l:6,jelen:4' -> {'lav-05l': 6, 'jelen': 4}; ignores malformed parts."""
    basket: dict[str, int] = {}
    for part in (text or "").split(","):
        slug, _, qty = part.strip().partition(":")
        if not slug:
            continue
        try:
            quantity = int(qty) if qty else 1
        except ValueError:
            quantity = 1
        basket[slug] = max(1, min(MAX_QUANTITY, quantity))
    return basket


def encode(basket: dict[str, int]) -> str:
    return ",".join(f"{slug}:{qty}" for slug, qty in basket.items())


def init_from_url() -> None:
    """Load the basket from the URL once per session."""
    if "basket" not in st.session_state:
        st.session_state.basket = parse(st.query_params.get(URL_KEY, ""))


def get() -> dict[str, int]:
    return st.session_state.get("basket", {})


def save(basket: dict[str, int]) -> None:
    st.session_state.basket = basket
    sync_url()


def sync_url() -> None:
    """Put the basket in the URL (or remove it when empty)."""
    basket = get()
    if basket:
        st.query_params[URL_KEY] = encode(basket)
    elif URL_KEY in st.query_params:
        del st.query_params[URL_KEY]


def add(slug: str, quantity: int = 1) -> None:
    basket = dict(get())
    basket[slug] = min(MAX_QUANTITY, basket.get(slug, 0) + quantity)
    save(basket)


def remove(slug: str) -> None:
    save({s: q for s, q in get().items() if s != slug})


def set_quantity(slug: str, quantity: int) -> None:
    basket = dict(get())
    basket[slug] = max(1, min(MAX_QUANTITY, int(quantity)))
    save(basket)


# ---------------------------------------------------------------------------
# Price calculations (pure pandas)
# ---------------------------------------------------------------------------


def chain_totals(day: pd.DataFrame, basket: dict[str, int]) -> pd.DataFrame:
    """One row per chain: how much of the basket it has and what that costs.

    Columns: shop, name, n_items, total, missing (list of beer names), complete.
    Sorted with complete chains first (cheapest first), then by most items.
    """
    rows = day[day["slug"].isin(basket)].copy()
    if rows.empty:
        return pd.DataFrame()
    rows["line"] = rows["price"] * rows["slug"].map(basket)
    names = rows.drop_duplicates("slug").set_index("slug")["name"]
    wanted = set(names.index)  # beers in the basket that have a price today

    out = rows.groupby("shop").agg(n_items=("slug", "nunique"), total=("line", "sum"))
    out["missing"] = [
        sorted(names[s] for s in wanted - set(rows.loc[rows["shop"] == shop, "slug"]))
        for shop in out.index
    ]
    out["complete"] = out["n_items"] == len(wanted)
    out = out.reset_index()
    out["name"] = out["shop"].apply(shop_display_name)
    return out.sort_values(
        ["complete", "n_items", "total"], ascending=[False, False, True]
    ).reset_index(drop=True)


def cheapest_split(
    day: pd.DataFrame, basket: dict[str, int], prefer: str | None = None
) -> pd.DataFrame:
    """Buy every beer where it's cheapest.

    One row per beer: slug, name, image_url, quantity, shop, chain, price, line,
    promo. Ties go to `prefer` (usually the best single chain), then to the chain
    that covers the most of the basket, so the list needs as few stops as possible.
    """
    rows = day[day["slug"].isin(basket)].copy()
    if rows.empty:
        return pd.DataFrame()
    coverage = rows.groupby("shop")["slug"].nunique()
    rows["preferred"] = rows["shop"] == prefer
    rows["coverage"] = rows["shop"].map(coverage)
    rows = rows.sort_values(
        ["slug", "price", "preferred", "coverage"], ascending=[True, True, False, False]
    )
    best = rows.drop_duplicates("slug").copy()
    best["quantity"] = best["slug"].map(basket)
    best["line"] = best["price"] * best["quantity"]
    best["chain"] = best["shop"].apply(shop_display_name)
    return best[
        ["slug", "name", "image_url", "quantity", "shop", "chain", "price", "line", "promo"]
    ]


def best_pair(
    day: pd.DataFrame, basket: dict[str, int], prefer: str | None = None
) -> pd.DataFrame:
    """Cheapest way to buy the whole basket in at most two chains.

    The full cheapest split often needs 4+ stores; two chains usually get most
    of the savings. Returns the split restricted to the best pair (same columns
    as cheapest_split), or an empty frame when no pair carries every beer.
    """
    rows = day[day["slug"].isin(basket)]
    wanted = rows["slug"].nunique()
    slugs_by_shop = rows.groupby("shop")["slug"].agg(set)

    best_total, best_split = None, pd.DataFrame()
    for a, b in combinations(sorted(slugs_by_shop.index), 2):
        if len(slugs_by_shop[a] | slugs_by_shop[b]) < wanted:
            continue
        split = cheapest_split(rows[rows["shop"].isin([a, b])], basket, prefer)
        total = split["line"].sum()
        if best_total is None or total < best_total - 1e-9:
            best_total, best_split = total, split
    return best_split
