"""
Supabase data access layer for the beer price dashboard.
"""

import pandas as pd
import streamlit as st

from supabase import Client, create_client


pd.set_option("future.infer_string", False)


SHOP_DISPLAY_NAMES = {
    "lidl": "Lidl",
    "dis": "Dis",
    "univerexport": "Univerexport",
    "maxi": "Maxi",
    "idea": "Idea",
    "roda": "Roda",
    "tempo": "Mega Maxi",
    "probar": "Probar",
    "aman": "Aman",
    "persu": "PerSu",
    "gomex": "Gomex",
    "nis": "NIS Petrol",
    "aroma": "Aroma",
    "sunce": "Sunce",
    "super": "Super Vero",
    "ananas": "Ananas",
}

# Supabase (PostgREST) caps every response at 1000 rows, so anything that can
# return more than that has to be fetched page by page.
PAGE_SIZE = 1000


def shop_display_name(slug: str) -> str:
    return SHOP_DISPLAY_NAMES.get(slug, slug.title())


class SupabaseDatabase:
    """Handles all reads from the Supabase database."""

    def __init__(self) -> None:
        self.client: Client = create_client(
            st.secrets["SUPABASE_URL"],
            st.secrets["SUPABASE_SERVICE_ROLE_KEY"],
        )

    def check_connection(self) -> None:
        """Verify that Supabase is reachable."""
        self.client.table("products").select("id").limit(1).execute()

    @staticmethod
    def _fetch_all(build_query) -> list[dict]:
        """Run a query page by page and return all rows.

        `build_query` must return a fresh, deterministically ordered query
        each call (builders are mutated by .range(), so they can't be reused).
        """
        rows: list[dict] = []
        start = 0
        while True:
            page = build_query().range(start, start + PAGE_SIZE - 1).execute().data
            rows.extend(page)
            if len(page) < PAGE_SIZE:
                return rows
            start += PAGE_SIZE

    def get_available_dates(self) -> list[str]:
        """Return all scrape dates that have price data, newest first.

        Reads scrape_runs (one row per run) instead of scanning every price row.
        "partial" runs still recorded prices, so they count; "failed" runs didn't.
        """

        rows = self._fetch_all(
            lambda: self.client.table("scrape_runs")
            .select("scrape_date")
            .in_("status", ["ok", "partial"])
            .order("scrape_date", desc=True)
        )

        return sorted(
            {row["scrape_date"] for row in rows},
            reverse=True,
        )

    def get_latest_date(self) -> str | None:
        """Return newest scrape date."""
        dates = self.get_available_dates()
        return dates[0] if dates else None

    def get_day_prices(self, scrape_date: str) -> pd.DataFrame:
        """Return every (product, shop) price for one scrape date, with product info.

        One row per price: product_id, slug, name, url, image_url,
        volume_liters, shop, price, promo, discount.
        """

        data = self._fetch_all(
            lambda: self.client.table("prices")
            .select(
                """
                product_id,
                shop,
                price,
                promo,
                discount,
                products(
                    slug,
                    name,
                    url,
                    image_url,
                    volume_liters
                )
                """
            )
            .eq("scrape_date", scrape_date)
            .order("id")
        )

        rows = [
            {
                "product_id": row["product_id"],
                "shop": row["shop"],
                "price": row["price"],
                "promo": bool(row["promo"]),
                "discount": row["discount"],
                **row["products"],
            }
            for row in data
        ]

        return pd.DataFrame(rows)

    def get_products(self) -> pd.DataFrame:
        """Return all products."""

        data = self._fetch_all(
            lambda: self.client.table("products").select("id,name,slug").order("name").order("id")
        )

        return pd.DataFrame(data)

    def get_price_history(
        self,
        product_id: int,
    ) -> pd.DataFrame:
        """Return historical prices for a product."""

        data = self._fetch_all(
            lambda: self.client.table("prices")
            .select("scrape_date,shop,price")
            .eq(
                "product_id",
                product_id,
            )
            .order("scrape_date")
            .order("id")
        )

        df = pd.DataFrame(data)

        if not df.empty:
            df["shop_display"] = df["shop"].apply(shop_display_name)
            df["scrape_date"] = pd.to_datetime(df["scrape_date"])

        return df


# ---------------------------------------------------------------------------
# Cached access for the Streamlit pages. New data lands once a day, so an hour
# of caching keeps widget changes from re-querying Supabase every rerun.
# ---------------------------------------------------------------------------

CACHE_TTL_SECONDS = 3600


@st.cache_resource(show_spinner=False)
def get_db() -> SupabaseDatabase:
    db = SupabaseDatabase()
    db.check_connection()
    return db


def connect_or_stop() -> SupabaseDatabase:
    """Return the shared database, or show a readable error and stop the page."""
    try:
        return get_db()
    except (KeyError, FileNotFoundError):
        st.error(
            "Nedostaju Supabase podaci za pristup. Kopiraj `.streamlit/secrets.toml.example` "
            "u `.streamlit/secrets.toml` i upiši Supabase URL i ključeve."
        )
    except Exception as e:
        st.error(f"Povezivanje sa Supabase nije uspelo: {e}")
    st.stop()


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def load_available_dates() -> list[str]:
    return get_db().get_available_dates()


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner="Učitavam cene...")
def load_day_prices(scrape_date: str) -> pd.DataFrame:
    return get_db().get_day_prices(scrape_date)


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def load_products() -> pd.DataFrame:
    return get_db().get_products()


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner="Učitavam istoriju cena...")
def load_price_history(product_id: int) -> pd.DataFrame:
    return get_db().get_price_history(product_id)
