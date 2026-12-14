"""Small HTML building blocks, styled by dashboard/style.css."""

from __future__ import annotations

from datetime import date
from html import escape
from urllib.parse import urlencode

import pandas as pd

from dashboard import basket

BEER_PAGE = "pivo"

MONTHS = ["jan", "feb", "mar", "apr", "maj", "jun", "jul", "avg", "sep", "okt", "nov", "dec"]


def rsd(value: float, decimals: int = 2) -> str:
    """Serbian number format: 1234.5 -> '1.234,50'."""
    text = f"{value:,.{decimals}f}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def nice_date(iso: str) -> str:
    d = date.fromisoformat(str(iso)[:10])
    return f"{d.day}. {MONTHS[d.month - 1]} {d.year}."


def page_url(page: str, **params: str) -> str:
    """Link to one of our pages. Carries the shopping list along, since our links
    are plain <a> tags that start a fresh session."""
    items = basket.get()
    if items:
        params[basket.URL_KEY] = basket.encode(items)
    query = urlencode(params, safe=":,")
    return f"{page}?{query}" if query else page


def beer_url(slug: str) -> str:
    return page_url(BEER_PAGE, beer=slug)


def badge(text: str, kind: str = "", title: str = "") -> str:
    title_attr = f' title="{escape(title)}"' if title else ""
    return f'<span class="pc-badge {kind}"{title_attr}>{escape(text)}</span>'


def change_badge(change_pct) -> str:
    if change_pct is None or pd.isna(change_pct) or abs(change_pct) < 0.5:
        return ""
    if change_pct < 0:
        return badge(f"▼ {abs(change_pct):.0f}% za 7 dana", "good")
    return badge(f"▲ {change_pct:.0f}% za 7 dana", "bad")


def tile(label: str, value: str, note: str = "", href: str | None = None) -> str:
    """Stat tile; `value` may contain trusted markup (e.g. <small>)."""
    tag = (
        f'a class="pc-tile" href="{escape(href)}" target="_self"'
        if href
        else 'div class="pc-tile"'
    )
    close = "a" if href else "div"
    note_html = f'<div class="pc-tile-note">{escape(note)}</div>' if note else ""
    return (
        f'<{tag}><div class="pc-tile-label">{escape(label)}</div>'
        f'<div class="pc-tile-value">{value}</div>{note_html}</{close}>'
    )


def tiles(items: list[str]) -> str:
    return f'<div class="pc-tiles">{"".join(items)}</div>'


def image(url: str | None, alt: str) -> str:
    if not url:
        return '<div class="pc-img"></div>'
    return (
        f'<img class="pc-img" src="{escape(url)}" alt="{escape(alt)}" '
        'loading="lazy" referrerpolicy="no-referrer">'
    )


def beer_card(row) -> str:
    """Card for one row of dashboard.data.summarize_day()."""
    badges = []
    if row.promo:
        badges.append(badge("Akcija"))
    if row.n_shops > 1 and row.max_price > row.best_price:
        saving = (row.max_price - row.best_price) / row.max_price * 100
        badges.append(
            badge(
                f"ušteda {saving:.0f}%",
                "neutral",
                f"U odnosu na najskuplji lanac: {row.max_shop}, {rsd(row.max_price)} RSD",
            )
        )
    badges.append(change_badge(row.change_pct))

    where = f"<b>{escape(', '.join(row.best_shops))}</b>"

    ppl = ""
    if row.price_per_liter and not pd.isna(row.price_per_liter):
        ppl = f'<span class="pc-ppl">{rsd(row.price_per_liter, 0)} RSD/l</span>'

    return (
        f'<a class="pc-card" href="{beer_url(row.slug)}" target="_self">'
        f"{image(row.image_url, row.name)}"
        '<div class="pc-body">'
        f'<div class="pc-name">{escape(row.name)}</div>'
        f'<div class="pc-price-row"><span class="pc-price">{rsd(row.best_price)} <small>RSD</small></span>{ppl}</div>'
        f'<div class="pc-meta">{where}</div>'
        f'<div class="pc-badges">{"".join(badges)}</div>'
        "</div></a>"
    )


def beer_grid(rows: pd.DataFrame) -> str:
    if rows.empty:
        return '<div class="pc-empty">Nijedno pivo ne odgovara filterima.</div>'
    return f'<div class="pc-grid">{"".join(beer_card(r) for r in rows.itertuples())}</div>'


def bar_list(items: list[dict]) -> str:
    """Rows of label / bar / value.

    Each item: label_html, value_html, fraction (0-1 bar length, or None for
    no bar), highlight (bool), optional href.
    """
    rows = []
    with_bars = any(item.get("fraction") is not None for item in items)
    for item in items:
        fill_class = "pc-fill" if item.get("highlight") else "pc-fill muted"
        width = max(2.0, min(100.0, (item.get("fraction") or 0) * 100))
        tag, close = ("div", "div")
        attrs = 'class="pc-row"'
        if item.get("href"):
            tag, close = "a", "a"
            attrs = f'class="pc-row" href="{escape(item["href"])}" target="_self"'
        track = ""
        if with_bars:
            track = (
                f'<span class="pc-track"><span class="{fill_class}" '
                f'style="width:{width:.1f}%; display:block"></span></span>'
            )
        rows.append(
            f"<{tag} {attrs}>"
            f'<span class="pc-row-label">{item["label_html"]}</span>'
            f"{track}"
            f'<span class="pc-row-value">{item["value_html"]}</span>'
            f"</{close}>"
        )
    list_class = "pc-list" if with_bars else "pc-list no-bars"
    return f'<div class="{list_class}">{"".join(rows)}</div>'
