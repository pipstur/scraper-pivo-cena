"""
Push local SQLite scraper data to Supabase.

Reads products, prices, and scrape_runs from a SQLite database and
synchronizes them with the Supabase PostgreSQL database.

By default (no date given) it pushes the FULL history -- use this once for
the initial sync. For the daily scheduled run, pass --date (or call
push_sqlite_to_supabase with only_date=...) so it only pushes that day's
prices/scrape_runs instead of re-sending the whole history every time.
Products are always fully synced either way since that table stays small.
"""

import argparse
import sqlite3
import tomllib
from datetime import date
from pathlib import Path

from supabase import create_client, Client

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Same file the Streamlit dashboard reads, so there's one place for credentials.
SECRETS_PATH = PROJECT_ROOT / ".streamlit" / "secrets.toml"
DEFAULT_DB_PATH = PROJECT_ROOT / "beer_prices.db"

CHUNK_SIZE = 500  # rows per upsert call, keeps request payloads reasonable


def _load_secrets() -> dict:
    if not SECRETS_PATH.exists():
        raise SystemExit(
            f"Missing {SECRETS_PATH}. Copy .streamlit/secrets.toml.example to "
            "secrets.toml and fill in your Supabase URL and keys."
        )
    with SECRETS_PATH.open("rb") as f:
        return tomllib.load(f)


def _chunked(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i : i + size]


class SupabasePusher:
    """Synchronizes scraper data from SQLite to Supabase."""

    def __init__(self, sqlite_path: str):
        self.sqlite_path = Path(sqlite_path)

        secrets = _load_secrets()
        self.client: Client = create_client(
            secrets["SUPABASE_URL"],
            secrets["SUPABASE_SERVICE_ROLE_KEY"],
        )

    def push(self, only_date: str | None = None) -> None:
        """
        Push local data to Supabase.

        Args:
            only_date: if given (YYYY-MM-DD), only prices and scrape_runs for
                that scrape_date are pushed -- use this for the daily
                scheduled run. If None, ALL history is pushed -- use this
                for the first sync, or an occasional full re-sync.
                Products are always pushed in full regardless, since that
                table is small and needs to stay current (name/image/volume
                can change).
        """
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row

            products = self._fetch_products(conn)
            product_map = self._push_products(products)

            prices = self._fetch_prices(conn, only_date)
            self._push_prices(prices, product_map)

            scrape_runs = self._fetch_scrape_runs(conn, only_date)
            self._push_scrape_runs(scrape_runs)

    def _fetch_products(self, conn: sqlite3.Connection) -> list[dict]:
        """Fetch products from SQLite. Tolerates older databases that
        predate the volume_liters column."""
        cols = {row[1] for row in conn.execute("PRAGMA table_info(products)")}
        select_cols = ["id", "slug", "name", "url", "image_url"]
        if "volume_liters" in cols:
            select_cols.append("volume_liters")

        cursor = conn.execute(f"SELECT {', '.join(select_cols)} FROM products")
        rows = [dict(row) for row in cursor.fetchall()]
        if "volume_liters" not in cols:
            for row in rows:
                row["volume_liters"] = None
        return rows

    def _fetch_prices(self, conn: sqlite3.Connection, only_date: str | None) -> list[dict]:
        """Fetch prices from SQLite, optionally restricted to one scrape_date."""
        query = """
            SELECT
                product_id,
                shop,
                price,
                promo,
                cheapest,
                discount,
                scrape_date,
                scraped_at
            FROM prices
        """
        params: tuple = ()
        if only_date is not None:
            query += " WHERE scrape_date = ?"
            params = (only_date,)

        cursor = conn.execute(query, params)
        return [dict(row) for row in cursor.fetchall()]

    def _fetch_scrape_runs(self, conn: sqlite3.Connection, only_date: str | None) -> list[dict]:
        """Fetch scrape_runs from SQLite, optionally restricted to one scrape_date."""
        # Older databases (before the scrape_runs table existed) won't have
        # this table -- treat that as "nothing to push" rather than erroring.
        table_exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='scrape_runs'"
        ).fetchone()
        if table_exists is None:
            return []

        query = """
            SELECT started_at, finished_at, scrape_date, products_discovered,
                   products_skipped, price_rows_recorded, status
            FROM scrape_runs
        """
        params: tuple = ()
        if only_date is not None:
            query += " WHERE scrape_date = ?"
            params = (only_date,)

        cursor = conn.execute(query, params)
        return [dict(row) for row in cursor.fetchall()]

    def _push_products(self, products: list[dict]) -> dict[int, int]:
        """
        Push products and return SQLite ID -> Supabase ID mapping.
        """
        if not products:
            return {}

        slug_to_supabase_id: dict[str, int] = {}

        for chunk in _chunked(products, CHUNK_SIZE):
            response = (
                self.client.table("products")
                .upsert(
                    [
                        {
                            "slug": product["slug"],
                            "name": product["name"],
                            "url": product["url"],
                            "image_url": product["image_url"],
                            "volume_liters": product["volume_liters"],
                        }
                        for product in chunk
                    ],
                    on_conflict="slug",
                )
                .execute()
            )
            for row in response.data:
                slug_to_supabase_id[row["slug"]] = row["id"]

        return {product["id"]: slug_to_supabase_id[product["slug"]] for product in products}

    def _push_prices(self, prices: list[dict], product_map: dict[int, int]) -> None:
        """Push prices to Supabase."""
        if not prices:
            return

        payload = [
            {
                "product_id": product_map[price["product_id"]],
                "shop": price["shop"],
                "price": price["price"],
                "promo": bool(price["promo"]),
                "cheapest": bool(price["cheapest"]),
                "discount": price["discount"],
                "scrape_date": price["scrape_date"],
                "scraped_at": price["scraped_at"],
            }
            for price in prices
        ]

        for chunk in _chunked(payload, CHUNK_SIZE):
            (
                self.client.table("prices")
                .upsert(chunk, on_conflict="product_id,shop,scrape_date")
                .execute()
            )

    def _push_scrape_runs(self, scrape_runs: list[dict]) -> None:
        """Push scrape_runs to Supabase. started_at is unique per run, so
        it's used as the conflict target (safe to re-push the same run)."""
        if not scrape_runs:
            return

        for chunk in _chunked(scrape_runs, CHUNK_SIZE):
            (self.client.table("scrape_runs").upsert(chunk, on_conflict="started_at").execute())


def push_sqlite_to_supabase(sqlite_path: str, only_date: str | None = None) -> None:
    """
    Synchronize SQLite scraper database with Supabase.

    Args:
        sqlite_path: Path to local SQLite database.
        only_date: if given (YYYY-MM-DD), restricts prices/scrape_runs sync
            to that date (fast, for daily scheduled runs). If None, pushes
            all history (slower, for the first sync or an occasional
            full re-sync).
    """
    pusher = SupabasePusher(sqlite_path)
    pusher.push(only_date=only_date)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db", default=str(DEFAULT_DB_PATH), help="Path to the local SQLite database"
    )
    parser.add_argument(
        "--date",
        default=None,
        help=(
            "Only push this scrape_date (YYYY-MM-DD), e.g. for the daily "
            "scheduled run. Defaults to 'today'. Pass --date all to push "
            "the FULL history instead (e.g. for the very first sync)."
        ),
    )
    args = parser.parse_args()

    if args.date == "all":
        only_date = None
    elif args.date is not None:
        only_date = args.date
    else:
        only_date = date.today().isoformat()

    push_sqlite_to_supabase(args.db, only_date=only_date)
