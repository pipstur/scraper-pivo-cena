from __future__ import annotations

import time

import requests

from scraper.config import (
    BASE_BACKOFF,
    BASE_URL,
    HEADERS,
    MAX_RATE_LIMIT_RETRIES,
    PAGE_URL_TEMPLATE,
    REQUEST_TIMEOUT,
)


class CenotekaClient:
    """HTTP client responsible for communicating with cenoteka.rs."""

    def __init__(self) -> None:
        self._session = requests.Session()
        self._session.headers.update(HEADERS)

    @staticmethod
    def listing_url(page: int) -> str:
        """Return the URL of a listing page."""
        if page == 1:
            return BASE_URL

        return PAGE_URL_TEMPLATE.format(page=page)

    def fetch(self, url: str) -> str | None:
        """
        Fetch a page.

        Returns the page HTML or None if the page cannot be retrieved, which
        the caller treats as "skip this one for today". HTTP 429 is waited out
        and retried (honoring Retry-After when the server sends it).
        """
        for attempt in range(1, MAX_RATE_LIMIT_RETRIES + 1):
            try:
                response = self._session.get(url, timeout=REQUEST_TIMEOUT)
            except requests.RequestException as exc:
                print(f"  ! Network error fetching {url}: {exc}")
                return None

            if response.status_code == 200:
                return response.text

            if response.status_code == 404:
                return None

            if response.status_code == 429:
                self._wait_for_retry(response, attempt, url)
                continue

            print(f"  ! Unexpected status {response.status_code} for {url}")
            return None

        print(f"  ! Giving up on {url} after {MAX_RATE_LIMIT_RETRIES} rate-limit retries")
        return None

    @staticmethod
    def _wait_for_retry(
        response: requests.Response,
        attempt: int,
        url: str,
    ) -> None:
        retry_after = response.headers.get("Retry-After")

        try:
            delay = float(retry_after) if retry_after else BASE_BACKOFF * attempt
        except ValueError:
            delay = BASE_BACKOFF * attempt

        print(
            f"  ! 429 rate limited on {url} "
            f"(attempt {attempt}/{MAX_RATE_LIMIT_RETRIES}), "
            f"waiting {delay:.0f}s ..."
        )

        time.sleep(delay)
