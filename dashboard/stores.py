"""
Store locations for each chain, from OpenStreetMap.

The dashboard reads the saved dashboard/stores.json. To refresh it (store
openings and closings), run:

    python -m dashboard.stores

Store data © OpenStreetMap contributors, available under the ODbL.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

STORES_PATH = Path(__file__).parent / "stores.json"

OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
OVERPASS_QUERY = """
[out:json][timeout:180];
area["ISO3166-1"="RS"][admin_level=2]->.rs;
(
  nwr(area.rs)["shop"~"^(supermarket|convenience|department_store|general|beverages)$"];
  nwr(area.rs)["amenity"="fuel"]["brand"~"NIS|НИС",i];
);
out tags center;
"""

# Checked in order, so "mega maxi" wins over "maxi". Patterns run on the
# lowercased, transliterated brand (or name, when there's no brand tag).
CHAIN_PATTERNS = [
    ("tempo", r"^mega maxi"),
    ("maxi", r"^maxi\b"),
    ("idea", r"^idea\b"),
    ("lidl", r"^lidl\b"),
    ("univerexport", r"^univerexport\b"),
    ("gomex", r"^gomex\b"),
    ("roda", r"^roda\b"),
    ("dis", r"^(super )?dis\b"),
    ("aman", r"^aman\b"),
    ("persu", r"^per ?su\b"),
    ("aroma", r"^aroma\b"),
    ("sunce", r"^sunce\b"),
    ("super", r"^super vero\b|^vero\b"),
    ("nis", r"^nis\b"),
]

_CYRILLIC = dict(
    zip(
        "абвгдђежзијклљмнњопрстћуфхцчџш",
        "a b v g d đ e ž z i j k l lj m n nj o p r s t ć u f h c č dž š".split(),
    )
)


def _latin(text: str) -> str:
    return "".join(_CYRILLIC.get(ch, ch) for ch in text.lower()).strip()


def chain_for(tags: dict) -> str | None:
    """Chain slug for an OSM element, or None if it isn't one of ours.

    The brand tag is trusted when present; otherwise the name has to start with
    the chain name (so a corner shop called "Sunce 2" isn't matched by accident
    unless it's tagged with no brand at all and named like the chain).
    """
    label = _latin(tags.get("brand") or tags.get("name") or "")
    if tags.get("amenity") == "fuel" and not label.startswith("nis"):
        return None
    for slug, pattern in CHAIN_PATTERNS:
        if re.search(pattern, label):
            if slug == "nis" and tags.get("amenity") != "fuel":
                return None
            return slug
    return None


def _address(tags: dict) -> str:
    street = " ".join(p for p in (tags.get("addr:street"), tags.get("addr:housenumber")) if p)
    return ", ".join(p for p in (street, tags.get("addr:city")) if p)


def fetch_stores() -> list[dict]:
    import requests

    # The public Overpass servers are often busy; try each one before giving up.
    for url in OVERPASS_URLS:
        try:
            response = requests.post(
                url,
                data={"data": OVERPASS_QUERY},
                headers={"User-Agent": "beer-price-dashboard/1.0"},
                timeout=240,
            )
            response.raise_for_status()
            elements = response.json()["elements"]
            break
        except (requests.RequestException, ValueError) as exc:
            print(f"  ! {url} failed: {exc}")
    else:
        raise SystemExit("All Overpass servers failed; try again later.")

    stores = []
    for element in elements:
        tags = element.get("tags", {})
        chain = chain_for(tags)
        center = element.get("center") or element
        if chain is None or "lat" not in center:
            continue
        stores.append(
            {
                "chain": chain,
                "name": tags.get("name") or tags.get("brand") or "",
                "address": _address(tags),
                "lat": round(center["lat"], 6),
                "lon": round(center["lon"], 6),
            }
        )
    return sorted(stores, key=lambda s: (s["chain"], s["lat"], s["lon"]))


def load_stores() -> list[dict]:
    if not STORES_PATH.exists():
        return []
    return json.loads(STORES_PATH.read_text())


if __name__ == "__main__":
    from collections import Counter

    stores = fetch_stores()
    # One store per line keeps the file small and its git diffs readable.
    lines = ",\n".join(json.dumps(s, ensure_ascii=False) for s in stores)
    STORES_PATH.write_text(f"[\n{lines}\n]\n")
    print(f"Saved {len(stores)} stores to {STORES_PATH}")
    for chain, count in Counter(s["chain"] for s in stores).most_common():
        print(f"  {chain}: {count}")
