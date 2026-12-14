import streamlit as st

import rootutils

rootutils.setup_root(__file__, indicator=".gitignore", pythonpath=True)

from dashboard import basket
from dashboard.theme import inject_css
from database.supabase_backend import connect_or_stop

st.set_page_config(page_title="Pivo cene", page_icon="🍺", layout="wide")
inject_css()
connect_or_stop()
basket.init_from_url()

n_in_basket = sum(basket.get().values())
pages = [
    st.Page("dashboard/views/today.py", title="Danas", icon="🍺", url_path="danas", default=True),
    st.Page("dashboard/views/beer.py", title="Pivo", icon="📈", url_path="pivo"),
    st.Page(
        "dashboard/views/korpa.py",
        title=f"Korpa ({n_in_basket})" if n_in_basket else "Korpa",
        icon="🛒",
        url_path="korpa",
    ),
    st.Page("dashboard/views/chains.py", title="Lanci", icon="🏪", url_path="lanci"),
    st.Page("dashboard/views/store_map.py", title="Mapa", icon="🗺️", url_path="mapa"),
]

page = st.navigation(pages, position="top")
# Switching pages from the menu clears the URL; put the shopping list back.
basket.sync_url()

# Streamlit folds the top navigation into a hidden side menu on phones;
# this row (CSS shows it only on narrow screens) keeps the pages one tap away.
with st.container(horizontal=True, key="mobile_nav", gap="small"):
    for p in pages:
        st.page_link(p)

page.run()
