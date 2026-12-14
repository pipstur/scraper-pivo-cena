"""SQLite storage for scraped products, prices and scrape runs."""

from __future__ import annotations

import sqlite3

from scraper.models import Price, Product
from scraper.parser import parse_volume_liters

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    image_url TEXT
);

CREATE TABLE IF NOT EXISTS prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id),
    shop TEXT NOT NULL,
    price REAL NOT NULL,
    promo INTEGER NOT NULL DEFAULT 0,
    cheapest INTEGER NOT NULL DEFAULT 0,
    discount TEXT,
    scrape_date TEXT NOT NULL,
    scraped_at TEXT NOT NULL,
    UNIQUE(product_id, shop, scrape_date)
);

CREATE INDEX IF NOT EXISTS idx_prices_product ON prices(product_id);
CREATE INDEX IF NOT EXISTS idx_prices_date ON prices(scrape_date);

CREATE TABLE IF NOT EXISTS scrape_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    scrape_date TEXT NOT NULL,
    products_discovered INTEGER,
    products_skipped INTEGER,
    price_rows_recorded INTEGER,
    status TEXT NOT NULL DEFAULT 'running'  -- running | ok | partial | failed
);
"""


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()

    # Migration: older databases won't have this column yet.
    cols = [row[1] for row in conn.execute("PRAGMA table_info(products)")]
    if "volume_liters" not in cols:
        conn.execute("ALTER TABLE products ADD COLUMN volume_liters REAL")
        conn.commit()


def start_run(conn: sqlite3.Connection, scrape_date: str, started_at: str) -> int:
    cur = conn.execute(
        "INSERT INTO scrape_runs (started_at, scrape_date, status) VALUES (?, ?, 'running')",
        (started_at, scrape_date),
    )
    conn.commit()
    return cur.lastrowid


def finish_run(
    conn: sqlite3.Connection,
    run_id: int,
    finished_at: str,
    products_discovered: int,
    products_skipped: int | None,
    price_rows_recorded: int,
    status: str,
) -> None:
    conn.execute(
        """
        UPDATE scrape_runs
        SET finished_at = ?, products_discovered = ?, products_skipped = ?,
            price_rows_recorded = ?, status = ?
        WHERE id = ?
        """,
        (finished_at, products_discovered, products_skipped, price_rows_recorded, status, run_id),
    )
    conn.commit()


def upsert_product(conn: sqlite3.Connection, product: Product) -> int:
    conn.execute(
        """
        INSERT INTO products (slug, name, url, image_url, volume_liters)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(slug) DO UPDATE SET
            name=excluded.name, url=excluded.url, image_url=excluded.image_url,
            volume_liters=excluded.volume_liters
        """,
        (
            product.slug,
            product.name,
            product.url,
            product.image_url,
            parse_volume_liters(product.name),
        ),
    )
    return conn.execute("SELECT id FROM products WHERE slug=?", (product.slug,)).fetchone()[0]


def upsert_price(
    conn: sqlite3.Connection,
    product_id: int,
    price: Price,
    discount: str | None,
    scrape_date: str,
    scraped_at: str,
) -> None:
    conn.execute(
        """
        INSERT INTO prices (product_id, shop, price, promo, cheapest, discount, scrape_date, scraped_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(product_id, shop, scrape_date)
        DO UPDATE SET price=excluded.price, promo=excluded.promo,
                      cheapest=excluded.cheapest, scraped_at=excluded.scraped_at
        """,
        (
            product_id,
            price.shop,
            price.price,
            price.promo,
            price.cheapest,
            discount,
            scrape_date,
            scraped_at,
        ),
    )
