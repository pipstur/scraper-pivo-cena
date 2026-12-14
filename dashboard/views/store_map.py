import math
from html import escape

import plotly.graph_objects as go
import streamlit as st

from dashboard import components as ui
from dashboard.data import chain_stats
from dashboard.stores import load_stores
from dashboard.theme import chart_layout, palette
from database.supabase_backend import load_available_dates, load_day_prices, shop_display_name

SERBIA_ZOOM = 6.1


@st.cache_data
def stores_by_chain() -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for store in load_stores():
        grouped.setdefault(store["chain"], []).append(store)
    return grouped


def fit_view(stores: list[dict]) -> tuple[dict, float]:
    """Center and zoom that roughly fit all the given stores."""
    lats = [s["lat"] for s in stores]
    lons = [s["lon"] for s in stores]
    center = {"lat": (min(lats) + max(lats)) / 2, "lon": (min(lons) + max(lons)) / 2}
    # Longitude degrees shrink with latitude; the map is about 1.4x wider than tall.
    extent = max(max(lats) - min(lats), (max(lons) - min(lons)) * math.cos(math.radians(44)) / 1.4)
    if extent < 0.01:
        return center, 13.0
    zoom = math.log2(170 / extent) - 0.4
    return center, max(SERBIA_ZOOM, min(13.0, zoom))


def google_maps_url(store: dict) -> str:
    return f"https://www.google.com/maps/search/?api=1&query={store['lat']},{store['lon']}"


dates = load_available_dates()
if not dates:
    st.warning("Još nema podataka o cenama. Prvo pokreni scraper.")
    st.stop()

stores = stores_by_chain()
if not stores:
    st.warning("Nema sačuvanih lokacija prodavnica. Pokreni `python -m dashboard.stores`.")
    st.stop()

day = load_day_prices(dates[0])
stats = chain_stats(day)
# Chains with prices today and at least one known store, cheapest first
chains = [row.shop for row in stats.itertuples() if row.shop in stores]

st.title("Mapa")
st.html(
    f'<p class="pc-sub">{sum(len(stores[c]) for c in chains)} prodavnica u {len(chains)} lanaca · '
    "cene važe za ceo lanac, ne za pojedinačnu prodavnicu</p>"
)

# Default to the cheapest chain with a real beer selection (not e.g. a fuel
# station chain that's cheap on its dozen beers).
n_beers = day["product_id"].nunique()
well_stocked = [row.shop for row in stats.itertuples() if row.n_products >= 0.2 * n_beers]
default_chain = next((c for c in chains if c in well_stocked), chains[0])

requested = st.query_params.get("lanac")
if "map_chain" not in st.session_state:
    st.session_state.map_chain = requested if requested in chains else default_chain

chain = st.pills(
    "Lanac",
    chains,
    key="map_chain",
    format_func=lambda slug: f"{shop_display_name(slug)} · {len(stores[slug])}",
    label_visibility="collapsed",
)
if chain is None:  # clicking the active pill deselects it; fall back to the default
    chain = default_chain
st.query_params["lanac"] = chain

selected = stores[chain]
p = palette()
center, zoom = fit_view(selected)

col_map, col_detail = st.columns([3, 2], gap="large")

with col_map:
    others = [s for c in chains if c != chain for s in stores[c]]
    fig = go.Figure()
    fig.add_trace(
        go.Scattermap(
            lat=[s["lat"] for s in others],
            lon=[s["lon"] for s in others],
            mode="markers",
            marker=dict(size=5, color=p["muted"], opacity=0.35),
            hoverinfo="skip",
            showlegend=False,
        )
    )
    fig.add_trace(
        go.Scattermap(
            lat=[s["lat"] for s in selected],
            lon=[s["lon"] for s in selected],
            mode="markers",
            marker=dict(size=11, color=p["accent"]),
            # Plotly fades unselected points after a click; keep the chain visible
            # and just enlarge the clicked store.
            selected=dict(marker=dict(size=17, opacity=1)),
            unselected=dict(marker=dict(opacity=1)),
            customdata=list(range(len(selected))),
            text=[s["name"] for s in selected],
            hovertext=[s["address"] or "adresa nepoznata" for s in selected],
            hovertemplate="<b>%{text}</b><br>%{hovertext}<extra></extra>",
            showlegend=False,
        )
    )
    fig.update_layout(
        chart_layout(
            height=560,
            map=dict(style=p["map_style"], center=center, zoom=zoom),
            # Keeps the user's pan/zoom across reruns until the chain changes
            uirevision=chain,
        )
    )
    event = st.plotly_chart(
        fig,
        width="stretch",
        on_select="rerun",
        selection_mode="points",
        config={"displayModeBar": False, "scrollZoom": True},
        key=f"store_map_{chain}",
    )
    st.caption(
        "Lokacije prodavnica: © OpenStreetMap saradnici (ODbL). "
        "Neke prodavnice možda nedostaju ili su zatvorene."
    )

clicked_store = None
for point in event.selection.points if event and event.selection else []:
    if point.get("curve_number") == 1:
        index = point.get("customdata")
        index = index[0] if isinstance(index, list) else index
        if isinstance(index, int) and 0 <= index < len(selected):
            clicked_store = selected[index]
            break

with col_detail:
    row = stats[stats["shop"] == chain].iloc[0]
    name = shop_display_name(chain)
    index_text = "—" if row.price_index != row.price_index else f"{row.price_index:.0f}"
    st.html(
        ui.tiles(
            [
                ui.tile("Indeks cena", index_text, "100 = prosek tržišta", ui.page_url("lanci")),
                ui.tile("Najjeftiniji za", f"{row.n_cheapest} <small>piva</small>"),
            ]
        )
    )

    if clicked_store:
        st.html(
            '<div class="pc-list" style="margin-top:12px; padding:12px 14px">'
            f'<div class="pc-name">{escape(clicked_store["name"])}</div>'
            f'<div class="pc-meta">{escape(clicked_store["address"] or "Adresa nije poznata")}</div>'
            f'<div class="pc-meta"><a href="{google_maps_url(clicked_store)}" target="_blank">'
            "Otvori u Google mapama ↗</a></div></div>"
        )
    else:
        st.caption("Klikni na prodavnicu na mapi za adresu i put do nje.")

    st.subheader(f"Najjeftinije u lancu {name}", anchor=False)
    in_chain = day[day["shop"] == chain].sort_values("price").head(10)
    st.html(
        ui.bar_list(
            [
                {
                    "label_html": escape(r.name),
                    "value_html": ui.rsd(r.price),
                    "fraction": None,
                    "href": ui.beer_url(r.slug),
                }
                for r in in_chain.itertuples()
            ]
        )
    )
