from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import basket
from dashboard import components as ui
from dashboard.theme import chart_layout, palette
from database.supabase_backend import (
    load_available_dates,
    load_day_prices,
    load_price_history,
    load_products,
    shop_display_name,
)

products = load_products()
dates = load_available_dates()
if products.empty or not dates:
    st.warning("Još nema proizvoda u bazi. Prvo pokreni scraper.")
    st.stop()

latest = load_day_prices(dates[0])
# Only offer beers that are still listed; the rest have history but no current price.
current = products[products["id"].isin(latest["product_id"])].sort_values("name")
slugs = current["slug"].tolist()
names = dict(zip(current["slug"], current["name"]))

requested = st.query_params.get("beer")
index = slugs.index(requested) if requested in slugs else None

st.title("Pivo")
slug = st.selectbox(
    "Izaberi pivo",
    slugs,
    index=index,
    format_func=names.get,
    placeholder="Pretraži pivo…",
    label_visibility="collapsed",
)

if slug is None:
    st.caption("Izaberi pivo da vidiš cene po lancima i kako su se menjale.")
    st.stop()

if st.query_params.get("beer") != slug:
    st.query_params["beer"] = slug

product_id = int(current.loc[current["slug"] == slug, "id"].iloc[0])
today = latest[latest["product_id"] == product_id].sort_values("price")
info = today.iloc[0]
history = load_price_history(product_id)
p = palette()

# Header
best = today["price"].min()
best_shops = sorted({shop_display_name(s) for s in today.loc[today["price"] == best, "shop"]})
lowest_ever = history["price"].min() if not history.empty else best
badges = []
if today.loc[today["price"] == best, "promo"].any():
    badges.append(ui.badge("Akcija"))
if best <= lowest_ever:
    badges.append(ui.badge("Najniža cena do sada", "good"))
if info["volume_liters"]:
    badges.append(ui.badge(f"{ui.rsd(best / info['volume_liters'], 0)} RSD/l", "neutral"))

st.html(
    f'<div class="pc-hero">{ui.image(info["image_url"], info["name"])}<div>'
    f'<div class="pc-tile-label">{escape(info["name"])} · najjeftinije danas</div>'
    f'<div class="pc-hero-price">{ui.rsd(best)} <small>RSD</small></div>'
    f'<div class="pc-meta"><b>{escape(", ".join(best_shops))}</b> · '
    f'<a href="{escape(info["url"])}" target="_blank">cenoteka.rs ↗</a></div>'
    f'<div class="pc-badges">{"".join(badges)}</div></div></div>'
)

in_basket = basket.get().get(slug, 0)
add_col, basket_col = st.columns([1, 3], vertical_alignment="center")
with add_col:
    st.button(
        "➕ Dodaj u korpu" if not in_basket else "➕ Dodaj još jedno",
        on_click=basket.add,
        args=(slug,),
        type="primary",
        width="stretch",
    )
with basket_col:
    if in_basket:
        st.html(
            f'<p class="pc-sub" style="margin:0">U korpi: <b>{in_basket}</b> · '
            f'<a href="{ui.page_url("korpa")}" target="_self">Otvori korpu →</a></p>'
        )
st.write("")

left, right = st.columns([2, 3], gap="large")

# Today's prices per chain
with left:
    st.subheader("Cene danas", anchor=False)
    worst = today["price"].max()
    items = []
    for row in today.itertuples():
        diff = row.price - best
        extra = f"<small>+{ui.rsd(diff, 0)}</small>" if diff > 0 else "<small>najjeftinije</small>"
        label = escape(shop_display_name(row.shop))
        promo = ui.badge("Akcija") + " " if row.promo else ""
        items.append(
            {
                "label_html": label,
                "value_html": f"{promo}{ui.rsd(row.price)}{extra}",
                "fraction": row.price / worst,
                "highlight": row.price == best,
            }
        )
    st.html(ui.bar_list(items))

# History
with right:
    st.subheader("Kretanje cene", anchor=False)
    if history.empty:
        st.info("Još nema istorije cena za ovo pivo.")
        st.stop()

    chain_options = sorted(history["shop_display"].unique())
    compare = st.multiselect(
        "Uporedi lance",
        chain_options,
        max_selections=3,
        placeholder="Uporedi do 3 lanca…",
        label_visibility="collapsed",
    )

    daily = history.groupby("scrape_date")["price"].agg(["min", "max"]).reset_index()
    cheapest_shop = history.loc[
        history.groupby("scrape_date")["price"].idxmin(), ["scrape_date", "shop_display"]
    ].set_index("scrape_date")["shop_display"]
    daily["where"] = daily["scrape_date"].map(cheapest_shop)

    fig = go.Figure()
    # Range across chains: a light wash between the highest and lowest price
    fig.add_trace(
        go.Scatter(
            x=daily["scrape_date"],
            y=daily["max"],
            mode="lines",
            line=dict(width=0),
            hoverinfo="skip",
            showlegend=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=daily["scrape_date"],
            y=daily["min"],
            mode="lines",
            line=dict(width=0),
            fill="tonexty",
            fillcolor=p["wash"],
            hoverinfo="skip",
            name="Raspon među lancima",
            showlegend=bool(compare),
        )
    )
    if compare:
        for color, chain in zip(p["series"], compare):
            series = history[history["shop_display"] == chain]
            fig.add_trace(
                go.Scatter(
                    x=series["scrape_date"],
                    y=series["price"],
                    mode="lines",
                    name=chain,
                    line=dict(color=color, width=2, shape="hv"),
                    hovertemplate=f"{escape(chain)}: %{{y:,.2f}} RSD<extra></extra>",
                )
            )
    else:
        fig.add_trace(
            go.Scatter(
                x=daily["scrape_date"],
                y=daily["min"],
                mode="lines",
                name="Najniža cena",
                line=dict(color=p["accent"], width=2, shape="hv"),
                customdata=daily[["where", "max"]],
                hovertemplate=(
                    "Najniža: %{y:,.2f} RSD (%{customdata[0]})"
                    "<br>Najviša: %{customdata[1]:,.2f} RSD<extra></extra>"
                ),
                showlegend=False,
            )
        )
        last = daily.iloc[-1]
        fig.add_trace(
            go.Scatter(
                x=[last["scrape_date"]],
                y=[last["min"]],
                mode="markers",
                marker=dict(size=9, color=p["accent"], line=dict(color=p["bg"], width=2)),
                hoverinfo="skip",
                showlegend=False,
            )
        )

    fig.update_layout(chart_layout(height=340, hovermode="x unified", showlegend=bool(compare)))
    fig.update_yaxes(ticksuffix=" RSD")
    # Numeric dates, since plotly's month names are English
    fig.update_xaxes(tickformat="%-d.%-m.", hoverformat="%-d.%-m.%Y.")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    if not compare:
        st.caption(
            "Linija je najniža cena tog dana, senka je raspon između najjeftinijeg i najskupljeg lanca."
        )

    # Quick stats
    last_30 = history[
        history["scrape_date"] >= history["scrape_date"].max() - pd.Timedelta(days=30)
    ]
    low = history.loc[history["price"].idxmin()]
    st.html(
        ui.tiles(
            [
                ui.tile(
                    "Najniža ikad",
                    f"{ui.rsd(low['price'])} <small>RSD</small>",
                    f"{low['shop_display']}, {ui.nice_date(low['scrape_date'].date().isoformat())}",
                ),
                ui.tile(
                    "Prosek najniže cene, 30 dana",
                    f"{ui.rsd(last_30.groupby('scrape_date')['price'].min().mean())} <small>RSD</small>",
                ),
                ui.tile("Praćeno", f"{history['scrape_date'].nunique()} <small>dana</small>"),
            ]
        )
    )
