from html import escape

import streamlit as st

from dashboard import components as ui
from dashboard.data import chain_stats, summarize_day
from database.supabase_backend import load_available_dates, load_day_prices

dates = load_available_dates()
if not dates:
    st.warning("Još nema podataka o cenama. Prvo pokreni scraper.")
    st.stop()

day = load_day_prices(dates[0])
stats = chain_stats(day)

st.title("Lanci")
st.html(f'<p class="pc-sub">Koji lanac je najjeftiniji za pivo · {ui.nice_date(dates[0])}</p>')

# Price index table with a diverging bar around 100
indexed = stats.dropna(subset=["price_index"])
max_dev = max(5.0, (indexed["price_index"] - 100).abs().max())

rows = []
for row in stats.itertuples():
    if row.price_index != row.price_index:  # NaN: too few comparable beers
        bar, index_text = "", "—"
    else:
        dev = row.price_index - 100
        width = abs(dev) / max_dev * 50
        side = "neg" if dev < 0 else "pos"
        bar = f'<span class="{side}" style="width:{width:.1f}%"></span>'
        index_text = f"{row.price_index:.0f}"
    rows.append(
        '<div class="pc-chain">'
        f"<span>{escape(row.name)}</span>"
        f'<div class="pc-div" title="Indeks {index_text}">{bar}</div>'
        f'<span class="pc-num"><b>{index_text}</b></span>'
        f'<span class="pc-num">{row.n_cheapest}</span>'
        f'<span class="pc-num">{row.n_products}</span>'
        "</div>"
    )

p_cheaper = '<span class="pc-key" style="background:var(--pc-cheaper)"></span>jeftiniji od proseka'
p_pricier = '<span class="pc-key" style="background:var(--pc-pricier)"></span>skuplji od proseka'
st.html(
    '<div class="pc-list">'
    '<div class="pc-chain-head"><span>Lanac</span><span>Cene u odnosu na prosek</span>'
    '<span class="pc-num">Indeks</span><span class="pc-num">Najjeftiniji</span>'
    '<span class="pc-num">Piva</span></div>'
    + "".join(rows)
    + "</div>"
    + f'<div class="pc-legend"><span>{p_cheaper}</span><span>{p_pricier}</span></div>'
)
st.caption(
    "Indeks 100 = uobičajena cena. 95 znači da je lanac u proseku 5% jeftiniji za ista piva. "
    "„Najjeftiniji” = za koliko piva lanac ima najnižu cenu (uključujući izjednačene)."
)

# Best deals in one chain
st.write("")
st.subheader("Najbolje ponude po lancu", anchor=False)
chain_name = st.pills(
    "Lanac", stats["name"].tolist(), default=stats["name"].iloc[0], label_visibility="collapsed"
)
if chain_name:
    shop = stats.loc[stats["name"] == chain_name, "shop"].iloc[0]
    beers = summarize_day(day)
    deals = beers[beers["best_shops"].apply(lambda shops: chain_name in shops)].copy()
    deals["spread"] = deals["max_price"] - deals["best_price"]
    deals = deals.sort_values("spread", ascending=False)
    st.caption(
        f"{len(deals)} piva je najjeftinije u lancu {chain_name}, "
        "poređano po tome koliko štediš u odnosu na najskuplji lanac."
    )
    st.html(ui.beer_grid(deals.head(12)))
