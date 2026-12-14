from html import escape

import plotly.graph_objects as go
import streamlit as st
from geopy.exc import GeopyError

from dashboard import components as ui
from dashboard.theme import chart_layout, palette
from database.supabase_backend import (
    DEFAULT_COORDS,
    get_shop_coords,
    load_available_dates,
    load_day_prices,
    maps_search_url,
    shop_display_name,
)

dates = load_available_dates()
if not dates:
    st.warning("Još nema podataka o cenama. Prvo pokreni scraper.")
    st.stop()

day = load_day_prices(dates[0])
shops = sorted(day["shop"].unique(), key=shop_display_name)

st.title("Mapa")
st.html(
    '<p class="pc-sub">Cene važe za ceo lanac, ne za pojedinačnu prodavnicu — '
    "tačka na mapi je okvirna lokacija lanca.</p>"
)

lats, lons, unlocated = [], [], []
for shop in shops:
    try:
        lat, lon = get_shop_coords(shop)
    except GeopyError:
        lat, lon = DEFAULT_COORDS
        unlocated.append(shop_display_name(shop))
    lats.append(lat)
    lons.append(lon)

names = [shop_display_name(s) for s in shops]

if unlocated:
    st.warning(
        f"Nije pronađena lokacija za: {', '.join(unlocated)}. "
        "Prikazani su u centru Srbije; osveži stranicu da probaš ponovo."
    )

p = palette()
col_map, col_detail = st.columns([3, 2], gap="large")

with col_map:
    fig = go.Figure(
        go.Scattermap(
            lat=lats,
            lon=lons,
            mode="markers+text",
            marker=dict(size=14, color=p["accent"]),
            text=names,
            textposition="top right",
            textfont=dict(color=p["text"], size=12),
            customdata=shops,
            hovertemplate="<b>%{text}</b><extra></extra>",
        )
    )
    fig.update_layout(
        chart_layout(
            height=520,
            map=dict(style=p["map_style"], zoom=6, center=dict(lat=44.2, lon=20.9)),
            clickmode="event+select",
        )
    )
    event = st.plotly_chart(
        fig,
        width="stretch",
        on_select="rerun",
        selection_mode="points",
        config={"displayModeBar": False},
        key="store_map",
    )

clicked = None
points = event.selection.points if event and event.selection else []
if points:
    clicked = points[0].get("customdata")
    if isinstance(clicked, list):
        clicked = clicked[0]

with col_detail:
    if clicked in shops:
        st.session_state.map_chain = shop_display_name(clicked)
    chain_name = st.selectbox("Lanac", names, key="map_chain")
    shop = shops[names.index(chain_name)]

    in_chain = day[day["shop"] == shop].sort_values("price").head(10)

    st.subheader(f"Najjeftinije u lancu {chain_name}", anchor=False)
    items = [
        {
            "label_html": escape(row.name),
            "value_html": ui.rsd(row.price),
            "fraction": None,
            "highlight": True,
            "href": ui.beer_url(row.slug),
        }
        for row in in_chain.itertuples()
    ]
    st.html(ui.bar_list(items))
    st.html(
        f'<p class="pc-sub" style="margin-top:8px"><a href="{escape(maps_search_url(shop))}" '
        f'target="_blank">Pronađi {escape(chain_name)} na Google mapama ↗</a></p>'
    )
