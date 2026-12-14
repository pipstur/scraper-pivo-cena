# scraper-pivo-cena

Tracks beer prices from [cenoteka.rs](https://cenoteka.rs/pivo/) so you can find the cheapest beers and where to buy them.

It has three parts:

1. **Scraper** (`scraper/`): collects every beer and its price at every shop once a day, and saves them to a local SQLite database (`beer_prices.db`).
2. **Pusher** (`database/supabase_pusher.py`): copies that day's data from SQLite to Supabase.
3. **Dashboard** (`app.py`, `dashboard/`): a Streamlit app in Serbian that reads from Supabase. It has four pages:
   - **Danas**: today's cheapest beers as cards, with search, size and chain filters, and the change over the last 7 days.
   - **Pivo**: one beer's prices at every chain today, plus its price history. You can link straight to a beer with `/pivo?beer=<slug>`.
   - **Korpa**: a shopping list. Add the beers you buy and see which chain is cheapest for the whole list, which chains are missing something, the best way to split it across two chains, and the cheapest possible split. The list is kept in the URL, so a bookmark or a shared link brings it back.
   - **Lanci**: how each chain's prices compare to the market average, and each chain's best deals.
   - **Mapa**: every store of a chain on a map (about 1,900 stores from OpenStreetMap), with the store's address, a Google Maps link, and the chain's cheapest beers.

`run_daily.sh` runs steps 1 and 2 together and is meant to be run by cron.

## Setup

Requires Python 3.11+.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Credentials

The dashboard and the pusher both read Supabase credentials from `.streamlit/secrets.toml`:

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

Fill in the values from your Supabase project under **Settings → API**. `secrets.toml` is git-ignored.

| Key | Used for |
|---|---|
| `SUPABASE_URL` | Project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Reads (dashboard) and writes (pusher) |
| `SUPABASE_ANON_KEY` | Not used yet |

### Supabase tables

The pusher expects these tables to exist:

| Table | Columns | Unique on |
|---|---|---|
| `products` | `id`, `slug`, `name`, `url`, `image_url`, `volume_liters` | `slug` |
| `prices` | `id`, `product_id` → `products.id`, `shop`, `price`, `promo`, `cheapest`, `discount`, `scrape_date` (date), `scraped_at` (timestamptz) | `product_id, shop, scrape_date` |
| `scrape_runs` | `id`, `started_at`, `finished_at`, `scrape_date`, `products_discovered`, `products_skipped`, `price_rows_recorded`, `status` | `started_at` |

## Usage

Run these from the project root with the venv active.

### Scrape

```bash
python -m scraper
```

A full run takes about 15 minutes, because it waits 3 seconds between requests to be polite to the site. It records each run in `scrape_runs` with one of these statuses:

- `ok`: the run finished normally.
- `partial`: more than 10% of products couldn't be fetched.
- `failed`: fewer than 100 products were found, which usually means the site changed or blocked us. Nothing is saved for that day.

### Push to Supabase

```bash
python database/supabase_pusher.py                    # today's data
python database/supabase_pusher.py --date 2026-12-01  # a specific day
python database/supabase_pusher.py --date all         # full history (first sync)
```

Pushing the same day twice is safe, because rows are upserted rather than duplicated.

### Dashboard

```bash
streamlit run app.py
```

Query results are cached for an hour. To see a fresh push straight away, use **Clear cache** in the app's menu.

### Daily cron job

`run_daily.sh` runs the scraper and then the pusher, writes a log to `logs/`, keeps the last 30 logs, and skips a run if the previous one is still going. It uses `.venv/bin/python3`, so create the venv first.

```cron
0 12 * * * /full/path/to/scraper-pivo-cena/run_daily.sh
```

Cron runs whatever code is in this folder at that moment. If you develop in the same folder, avoid switching branches or editing `run_daily.sh` around the scheduled time. Better still, run cron from a separate clone that only pulls `main`.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

The tests cover the shopping list math (`tests/test_basket.py`).

## Project layout

```
scraper/
  __main__.py   # entry point: listing pages -> product pages -> SQLite
  client.py     # HTTP fetching with rate-limit retries
  parser.py     # HTML parsing for cenoteka.rs
  db.py         # SQLite schema and writes
  config.py     # URLs, delays, data quality limits
  models.py     # Product and Price dataclasses
database/
  supabase_pusher.py   # SQLite -> Supabase
  supabase_backend.py  # Supabase reads for the dashboard
app.py                 # dashboard entry point: theme, navigation
dashboard/
  views/               # one file per page (danas, pivo, korpa, lanci, mapa)
  basket.py            # shopping list: url state and per-chain totals
  data.py              # per-beer and per-chain calculations
  components.py        # HTML cards, tiles and lists
  theme.py, style.css  # colors (light and dark) and styling
  stores.py            # store locations from OpenStreetMap -> stores.json
run_daily.sh           # cron wrapper
```

## Limitations

- Prices are per chain, not per store. cenoteka.rs doesn't say which branch a price came from.
- Store locations come from OpenStreetMap, so a few stores may be missing or already closed. Refresh them with `python -m dashboard.stores` (the result is saved to `dashboard/stores.json`; commit it).
- Volume (and so price per liter) is parsed from the product name. Products with unusual names may not have a volume.
