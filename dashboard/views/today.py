from datetime import date, timedelta

import streamlit as st

from dashboard import components as ui
from dashboard.data import SIZES, summarize_day
from database.supabase_backend import load_available_dates, load_day_prices, shop_display_name

PAGE_SIZE = 24
SORTS = {
    "Najniža cena": ("best_price", True),
    "Najbolja cena po litru": ("price_per_liter", True),
    "Najveći pad cene (7 dana)": ("change_pct", True),
    "Najveća razlika među lancima": ("spread", False),
}

dates = load_available_dates()
if not dates:
    st.warning("Još nema podataka o cenama. Prvo pokreni scraper.")
    st.stop()

head, date_col = st.columns([4, 1], vertical_alignment="bottom")
with date_col:
    selected_date = st.selectbox(
        "Datum", dates, index=0, format_func=ui.nice_date, label_visibility="collapsed"
    )

day = load_day_prices(selected_date)
# Prices rarely move day to day, so changes are measured against a week earlier.
week_before = (date.fromisoformat(selected_date) - timedelta(days=7)).isoformat()
earlier = [d for d in dates if d <= week_before]
previous = load_day_prices(earlier[0]) if earlier else None
beers = summarize_day(day, previous)

if beers.empty:
    st.warning("Za ovaj datum nema cena.")
    st.stop()

beers["spread"] = beers["max_price"] - beers["best_price"]

with head:
    st.title("Najjeftinije pivo")
    st.html(
        f'<p class="pc-sub">{len(beers)} piva u {day["shop"].nunique()} lanaca · '
        f"cene sa cenoteka.rs, {ui.nice_date(selected_date)}</p>"
    )

# Highlights
cheapest = beers.iloc[0]
best_value = beers.dropna(subset=["price_per_liter"]).nsmallest(1, "price_per_liter").iloc[0]
drops = beers.dropna(subset=["change_pct"])
drops = drops[drops["change_pct"] < -0.5]
on_promo = int(beers["promo"].sum())

highlights = [
    ui.tile(
        "Najjeftinije pivo",
        f"{ui.rsd(cheapest.best_price)} <small>RSD</small>",
        f"{cheapest['name']} · {', '.join(cheapest.best_shops)}",
        ui.beer_url(cheapest.slug),
    ),
    ui.tile(
        "Najbolja cena po litru",
        f"{ui.rsd(best_value.price_per_liter, 0)} <small>RSD/l</small>",
        f"{best_value['name']} · {', '.join(best_value.best_shops)}",
        ui.beer_url(best_value.slug),
    ),
]
if not drops.empty:
    biggest_drop = drops.nsmallest(1, "change_pct").iloc[0]
    highlights.append(
        ui.tile(
            "Najveći pad cene za 7 dana",
            f"▼ {abs(biggest_drop.change_pct):.0f}%",
            f"{biggest_drop['name']} · sad {ui.rsd(biggest_drop.best_price)} RSD",
            ui.beer_url(biggest_drop.slug),
        )
    )
else:
    highlights.append(ui.tile("Najveći pad cene za 7 dana", "—", "Nema pojeftinjenja"))
highlights.append(
    ui.tile("Na akciji", f"{on_promo} <small>piva</small>", "najniža cena je akcijska")
)
st.html(ui.tiles(highlights))

# Filters
st.write("")
f_search, f_sort = st.columns([3, 2])
with f_search:
    search = st.text_input(
        "Pretraga",
        placeholder="Pretraži pivo, npr. Lav, Jelen, limenka…",
        label_visibility="collapsed",
    )
with f_sort:
    sort_label = st.selectbox("Sortiraj", list(SORTS), label_visibility="collapsed")

f_size, f_chain, f_promo = st.columns([3, 2, 1], vertical_alignment="center")
with f_size:
    sizes = st.pills("Veličina", SIZES, selection_mode="multi", label_visibility="collapsed")
with f_chain:
    chain_names = sorted({shop_display_name(s) for s in day["shop"].unique()})
    chains = st.multiselect(
        "Lanci", chain_names, placeholder="Svi lanci", label_visibility="collapsed"
    )
with f_promo:
    promo_only = st.toggle("Samo akcije")

view = beers
if search:
    view = view[view["name"].str.contains(search, case=False, na=False, regex=False)]
if sizes:
    view = view[view["size"].isin(sizes)]
if chains:
    view = view[view["best_shops"].apply(lambda shops: any(c in shops for c in chains))]
if promo_only:
    view = view[view["promo"]]

sort_column, ascending = SORTS[sort_label]
if sort_column == "change_pct":
    view = view.dropna(subset=["change_pct"])
view = view.sort_values(sort_column, ascending=ascending, na_position="last")

# Reset paging whenever the filters change
filter_key = (selected_date, search, tuple(sizes or []), tuple(chains), promo_only, sort_label)
if st.session_state.get("today_filter_key") != filter_key:
    st.session_state.today_filter_key = filter_key
    st.session_state.today_limit = PAGE_SIZE

limit = st.session_state.today_limit
if chains:
    st.caption(f"{len(view)} piva najjeftinije u: {', '.join(chains)}")
elif len(view) != len(beers):
    st.caption(f"{len(view)} od {len(beers)} piva")

st.html(ui.beer_grid(view.head(limit)))

if len(view) > limit:
    st.write("")
    _, more_col, _ = st.columns([2, 1, 2])
    if more_col.button(f"Prikaži još ({len(view) - limit})", width="stretch"):
        st.session_state.today_limit += PAGE_SIZE
        st.rerun()
