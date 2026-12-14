from html import escape

import streamlit as st

from dashboard import basket
from dashboard import components as ui
from database.supabase_backend import load_available_dates, load_day_prices

dates = load_available_dates()
if not dates:
    st.warning("Još nema podataka o cenama. Prvo pokreni scraper.")
    st.stop()

day = load_day_prices(dates[0])
beers = day.drop_duplicates("slug").set_index("slug").sort_values("name")
items = basket.get()


def _add_selected() -> None:
    slug = st.session_state.get("korpa_add")
    if slug:
        basket.add(slug)
    st.session_state.korpa_add = None


def _quantity_changed(slug: str) -> None:
    basket.set_quantity(slug, st.session_state[f"qty_{slug}"])


st.title("Moja korpa")
st.html(
    '<p class="pc-sub">Dodaj piva koja kupuješ i vidi gde je cela korpa najjeftinija · '
    f"cene od {ui.nice_date(dates[0])}</p>"
)

st.selectbox(
    "Dodaj pivo",
    [s for s in beers.index if s not in items],
    index=None,
    key="korpa_add",
    format_func=lambda slug: beers.at[slug, "name"],
    placeholder="➕ Dodaj pivo u korpu…",
    on_change=_add_selected,
    label_visibility="collapsed",
)

if not items:
    st.html(
        '<div class="pc-empty">Korpa je prazna. Dodaj pivo iznad, klikni „Dodaj u korpu” '
        "na stranici bilo kog piva, ili kreni od nekog od ovih:</div>"
    )
    # The beers sold in the most chains: a sensible starting point for most lists
    popular = day.groupby("slug")["shop"].nunique().sort_values(ascending=False).head(8).index
    with st.container(horizontal=True, horizontal_alignment="center", gap="small"):
        for slug in popular:
            st.button(
                f"➕ {beers.at[slug, 'name']}",
                key=f"quick_{slug}",
                on_click=basket.add,
                args=(slug,),
            )
    st.stop()

# Beers that disappeared from cenoteka keep their spot but can't be priced today
unpriced = [slug for slug in items if slug not in beers.index]
priced = {slug: qty for slug, qty in items.items() if slug in beers.index}

# --- The list itself ---------------------------------------------------------
list_col, result_col = st.columns([2, 3], gap="large")

with list_col:
    st.subheader(f"Stavke ({sum(items.values())})", anchor=False)
    for slug, qty in items.items():
        known = slug in beers.index
        name = beers.at[slug, "name"] if known else slug
        # A horizontal container (unlike columns) stays one row on phones
        with st.container(
            horizontal=True, vertical_alignment="center", gap="small", key=f"item_{slug}"
        ):
            image = ui.image(beers.at[slug, "image_url"], name) if known else ""
            note = "" if known else '<div class="pc-meta">nema cene danas</div>'
            st.html(
                f'<a class="pc-basket-item" href="{ui.beer_url(slug)}" target="_self">'
                f'{image}<span class="pc-name">{escape(name)}</span></a>{note}',
                width="stretch",
            )
            st.number_input(
                "Količina",
                min_value=1,
                max_value=basket.MAX_QUANTITY,
                value=qty,
                step=1,
                key=f"qty_{slug}",
                on_change=_quantity_changed,
                args=(slug,),
                label_visibility="collapsed",
                width=150,
            )
            st.button("✕", key=f"rm_{slug}", on_click=basket.remove, args=(slug,), help="Ukloni")

    st.button("Isprazni korpu", type="tertiary", on_click=basket.save, args=({},))

if not priced:
    with result_col:
        st.info("Nijedno pivo iz korpe trenutno nema cenu na cenoteka.rs.")
    st.stop()


# --- Where to buy ------------------------------------------------------------
def _stops(n: int) -> str:
    return f"{n} {'lanac' if n == 1 else 'lanca' if n < 5 else 'lanaca'}"


def _split_html(split) -> str:
    """The split grouped per chain, each chain linking to its stores on the map."""
    groups = []
    for shop, group in split.groupby("shop", sort=False):
        lines = "".join(
            f'<div class="pc-row"><span class="pc-row-label">{row.quantity}× {escape(row.name)}'
            f"{' ' + ui.badge('Akcija') if row.promo else ''}</span>"
            f'<span class="pc-row-value">{ui.rsd(row.line)}</span></div>'
            for row in group.itertuples()
        )
        groups.append(
            '<div class="pc-list no-bars pc-split"><div class="pc-split-head">'
            f'<a href="{ui.page_url("mapa", lanac=shop)}" target="_self">'
            f"{escape(group['chain'].iloc[0])}</a>"
            f"<span>{ui.rsd(group['line'].sum())} RSD</span></div>{lines}</div>"
        )
    return "".join(groups)


chains = basket.chain_totals(day, priced)
complete = chains[chains["complete"]]
best = complete.iloc[0] if not complete.empty else None
prefer = best["shop"] if best is not None else None

# Splitting only makes sense when it actually saves something over fewer stops.
single_total = best["total"] if best is not None else None
pair = basket.best_pair(day, priced, prefer)
if pair.empty or (single_total is not None and pair["line"].sum() > single_total - 0.5):
    pair = None
full = basket.cheapest_split(day, priced, prefer)
baseline = pair["line"].sum() if pair is not None else single_total
if full["shop"].nunique() <= (2 if pair is not None else 1) or (
    baseline is not None and full["line"].sum() > baseline - 0.5
):
    full = None

with result_col:
    st.subheader("Gde kupiti", anchor=False)
    highlights = []
    if best is not None:
        saving = complete["total"].max() - best["total"]
        if len(complete) == 1:
            note = "jedini lanac koji ima sve"
        elif saving >= 0.5:
            note = f"{ui.rsd(saving, 0)} RSD jeftinije od najskupljeg lanca"
        else:
            note = "isto u svim lancima koji imaju sve"
        highlights.append(
            ui.tile(
                f"Sve u jednom lancu: {best['name']}",
                f"{ui.rsd(best['total'])} <small>RSD</small>",
                note,
                ui.page_url("mapa", lanac=best["shop"]),
            )
        )
    else:
        top = chains.iloc[0]
        highlights.append(
            ui.tile(
                "Nijedan lanac nema sve",
                f"{top['n_items']}/{len(priced)} <small>piva</small>",
                f"najviše ima {top['name']}",
            )
        )
    if pair is not None:
        pair_names = " + ".join(pair.drop_duplicates("shop")["chain"])
        less = (
            f"{ui.rsd(single_total - pair['line'].sum(), 0)} RSD manje nego u jednom lancu"
            if single_total is not None
            else "jedino tako možeš kupiti sve"
        )
        highlights.append(
            ui.tile(
                f"U dva lanca: {pair_names}",
                f"{ui.rsd(pair['line'].sum())} <small>RSD</small>",
                less,
            )
        )
    elif full is not None:
        highlights.append(
            ui.tile(
                f"Najjeftinije u više lanaca ({_stops(full['shop'].nunique())})",
                f"{ui.rsd(full['line'].sum())} <small>RSD</small>",
            )
        )
    st.html(ui.tiles(highlights))

    if unpriced:
        st.caption("Bez cene danas (nisu uračunata): " + ", ".join(unpriced))

    # Every chain, complete ones first
    rows = []
    for row in chains.itertuples():
        if row.complete:
            diff = row.total - single_total
            extra_html = (
                "<small>najjeftinije</small>"
                if diff < 0.005
                else f"<small>+{ui.rsd(diff, 0)}</small>"
            )
            label = f"<b>{escape(row.name)}</b>"
            value = f"{ui.rsd(row.total)}{extra_html}"
        else:
            missing = escape(", ".join(row.missing))
            label = f'{escape(row.name)}<div class="pc-meta">nema: {missing}</div>'
            # Incomplete baskets aren't comparable, so their totals are muted
            value = (
                f'<span class="pc-muted">{ui.rsd(row.total)}</span>'
                f"<small>{row.n_items}/{len(priced)}</small>"
            )
        rows.append(
            {
                "label_html": label,
                "value_html": value,
                "fraction": None,
                "href": ui.page_url("mapa", lanac=row.shop),
            }
        )
    st.html(ui.bar_list(rows))
    st.caption("Klikni na lanac da vidiš njegove prodavnice na mapi.")

    if pair is not None:
        st.subheader("Podela na dva lanca", anchor=False)
        st.html(_split_html(pair))

    if full is not None:
        extra_saving = (baseline or full["line"].sum()) - full["line"].sum()
        label = f"Najjeftinije moguće: {_stops(full['shop'].nunique())}, {ui.rsd(full['line'].sum())} RSD"
        if baseline is not None:
            label += f" (još {ui.rsd(extra_saving, 0)} RSD manje)"
        # Collapsed when there's a two-chain option: few people visit 4+ stores
        with st.expander(label, expanded=pair is None):
            st.html(_split_html(full))
