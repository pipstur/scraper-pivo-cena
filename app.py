import streamlit as st

import rootutils

rootutils.setup_root(__file__, indicator=".gitignore", pythonpath=True)

from dashboard.theme import inject_css
from database.supabase_backend import connect_or_stop

st.set_page_config(page_title="Pivo cene", page_icon="🍺", layout="wide")
inject_css()
connect_or_stop()

pages = [
    st.Page("dashboard/views/today.py", title="Danas", icon="🍺", url_path="danas", default=True),
    st.Page("dashboard/views/beer.py", title="Pivo", icon="📈", url_path="pivo"),
    st.Page("dashboard/views/chains.py", title="Lanci", icon="🏪", url_path="lanci"),
    st.Page("dashboard/views/store_map.py", title="Mapa", icon="🗺️", url_path="mapa"),
]

st.navigation(pages, position="top").run()
