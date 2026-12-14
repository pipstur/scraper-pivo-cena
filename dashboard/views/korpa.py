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
        '<div class="pc-empty">Korpa je prazna. Dodaj pivo iznad, ili klikni '
        "„Dodaj u korpu” na stranici bilo kog piva.</div>"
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
chains = basket.chain_totals(day, priced)
complete = chains[chains["complete"]]
best = complete.iloc[0] if not complete.empty else None
split = basket.cheapest_split(day, priced, prefer=best["shop"] if best is not None else None)
split_total = split["line"].sum()
split_stops = split["shop"].nunique()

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
    extra = f" · {ui.rsd(best['total'] - split_total, 0)} RSD manje" if best is not None else ""
    highlights.append(
        ui.tile(
            "Najjeftinije u više lanaca" if split_stops > 1 else "Najjeftinija kombinacija",
            f"{ui.rsd(split_total)} <small>RSD</small>",
            f"{split_stops} {'lanac' if split_stops == 1 else 'lanca' if split_stops < 5 else 'lanaca'}{extra}",
        )
    )
    st.html(ui.tiles(highlights))

    if unpriced:
        st.caption("Bez cene danas (nisu uračunata): " + ", ".join(unpriced))

    # Every chain, complete ones first
    rows = []
    best_total = best["total"] if best is not None else None
    for row in chains.itertuples():
        if row.complete:
            diff = row.total - best_total if best_total is not None else 0
            extra_html = (
                "<small>najjeftinije</small>"
                if diff < 0.005
                else f"<small>+{ui.rsd(diff, 0)}</small>"
            )
            label = f"<b>{escape(row.name)}</b>"
        else:
            extra_html = f"<small>{row.n_items}/{len(priced)}</small>"
            label = f"{escape(row.name)}<div class=\"pc-meta\">nema: {escape(', '.join(row.missing))}</div>"
        rows.append(
            {
                "label_html": label,
                # Incomplete baskets aren't comparable, so their totals are muted
                "value_html": (
                    f"{ui.rsd(row.total)}{extra_html}"
                    if row.complete
                    else f'<span class="pc-muted">{ui.rsd(row.total)}</span>{extra_html}'
                ),
                "fraction": None,
                "href": ui.page_url("mapa", lanac=row.shop),
            }
        )
    st.html(ui.bar_list(rows))
    st.caption("Klikni na lanac da vidiš njegove prodavnice na mapi.")

    # Cheapest split, grouped by chain
    if split_stops > 1:
        st.subheader("Najjeftinije po lancima", anchor=False)
        groups = []
        for shop, group in split.groupby("shop", sort=False):
            lines = "".join(
                f'<div class="pc-row"><span class="pc-row-label">{row.quantity}× {escape(row.name)}'
                f'{" " + ui.badge("Akcija") if row.promo else ""}</span>'
                f'<span class="pc-row-value">{ui.rsd(row.line)}</span></div>'
                for row in group.itertuples()
            )
            groups.append(
                f'<div class="pc-list no-bars pc-split">'
                f'<div class="pc-split-head"><a href="{ui.page_url("mapa", lanac=shop)}" target="_self">'
                f"{escape(group['chain'].iloc[0])}</a><span>{ui.rsd(group['line'].sum())} RSD</span></div>"
                f"{lines}</div>"
            )
        st.html("".join(groups))
