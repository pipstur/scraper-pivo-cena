#!/usr/bin/env bash
#
# Runs the full daily pipeline: the scraper (python -m scraper), then
# database/supabase_pusher.py.
# Meant to be triggered once a day by cron.
#
# Usage (from crontab): /full/path/to/run_daily.sh
#
# IMPORTANT: edit PYTHON_BIN below to point at the python3 inside your venv
# (e.g. .venv/bin/python3). cron does NOT activate your shell profile or any
# venv/conda environment, so a bare "python3" here would likely resolve to
# the system Python that's missing requests/bs4/supabase/dotenv, and fail
# silently as far as cron is concerned (it'll just show up in the log).

set -uo pipefail

# ---------------------------------------------------------------------------
# Config -- edit these two lines for your machine
# ---------------------------------------------------------------------------
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="${PROJECT_DIR}/.venv/bin/python3"   # <-- point this at your venv's python3

# ---------------------------------------------------------------------------
LOCK_FILE="/tmp/beer_scraper.lock"
LOG_DIR="${PROJECT_DIR}/logs"
KEEP_LOGS=30   # how many past run logs to keep before pruning old ones

mkdir -p "$LOG_DIR"
TIMESTAMP="$(date +%Y-%m-%d_%H-%M-%S)"
LOG_FILE="${LOG_DIR}/run_${TIMESTAMP}.log"

# Prevent two runs from overlapping (e.g. if yesterday's run is still going
# because of heavy rate-limit backoff when today's cron fires).
exec 200>"$LOCK_FILE"
if ! flock -n 200; then
    echo "$(date): another run is already in progress (lock held) -- skipping this trigger." \
        >> "${LOG_DIR}/skipped_overlaps.log"
    exit 1
fi

cd "$PROJECT_DIR"

{
    echo "=== Daily run started: $(date -Iseconds) ==="

    echo ""
    echo "--- Step 1/2: python -m scraper ---"
    "$PYTHON_BIN" -m scraper
    SCRAPE_EXIT=$?
    echo "scraper exited with code ${SCRAPE_EXIT}"

    echo ""
    echo "--- Step 2/2: supabase_pusher.py ---"
    # Runs even if the scrape failed/partial: this still syncs that day's
    # scrape_runs row (including a 'failed' status) so you can see the
    # failure from Supabase too, not just in a local log file.
    "$PYTHON_BIN" database/supabase_pusher.py
    PUSH_EXIT=$?
    echo "database/supabase_pusher.py exited with code ${PUSH_EXIT}"

    echo ""
    echo "=== Daily run finished: $(date -Iseconds) ==="
    echo "scrape_exit=${SCRAPE_EXIT} push_exit=${PUSH_EXIT}"
} >> "$LOG_FILE" 2>&1

# Prune old logs, keep only the most recent $KEEP_LOGS
ls -1t "${LOG_DIR}"/run_*.log 2>/dev/null | tail -n +$((KEEP_LOGS + 1)) | xargs -r rm --

# Propagate failure so cron's own error handling (e.g. MAILTO, or an external
# monitoring ping) can pick it up, while still having run both steps above.
if [ "$SCRAPE_EXIT" -ne 0 ] || [ "$PUSH_EXIT" -ne 0 ]; then
    exit 1
fi
exit 0