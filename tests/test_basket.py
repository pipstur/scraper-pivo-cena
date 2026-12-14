import pandas as pd
import pytest

from dashboard import basket


def day_prices(rows):
    """A day of prices from (slug, shop, price) tuples."""
    return pd.DataFrame(
        [
            {"slug": slug, "name": slug.upper(), "image_url": None, "shop": shop,
             "price": price, "promo": False}
            for slug, shop, price in rows
        ]
    )


# Three chains, three beers:
#   lav:    lidl 70, maxi 80, idea 75
#   jelen:  lidl 60, maxi 50, idea 55
#   amstel:          maxi 90, idea 85   (lidl doesn't carry it)
DAY = day_prices(
    [
        ("lav", "lidl", 70), ("lav", "maxi", 80), ("lav", "idea", 75),
        ("jelen", "lidl", 60), ("jelen", "maxi", 50), ("jelen", "idea", 55),
        ("amstel", "maxi", 90), ("amstel", "idea", 85),
    ]
)  # fmt: skip


# --- URL format ---------------------------------------------------------------


def test_parse_reads_quantities():
    assert basket.parse("lav:6,jelen:2") == {"lav": 6, "jelen": 2}


def test_parse_defaults_and_clamps_bad_quantities():
    assert basket.parse("lav,jelen:x,amstel:0,tuborg:500") == {
        "lav": 1,
        "jelen": 1,
        "amstel": 1,
        "tuborg": basket.MAX_QUANTITY,
    }


@pytest.mark.parametrize("text", ["", None, ",,", " , "])
def test_parse_empty(text):
    assert basket.parse(text) == {}


def test_encode_round_trips():
    items = {"lav": 6, "jelen-limenka-033l": 2}
    assert basket.parse(basket.encode(items)) == items


# --- One chain ------------------------------------------------------------------


def test_chain_totals_multiplies_quantities():
    totals = basket.chain_totals(DAY, {"lav": 2, "jelen": 3}).set_index("shop")
    assert totals.loc["lidl", "total"] == 2 * 70 + 3 * 60
    assert totals.loc["maxi", "total"] == 2 * 80 + 3 * 50
    assert totals.loc["idea", "total"] == 2 * 75 + 3 * 55


def test_chain_totals_ranks_complete_chains_first_then_cheapest():
    totals = basket.chain_totals(DAY, {"lav": 1, "jelen": 1, "amstel": 1})
    # idea 215 and maxi 220 have everything; lidl is cheaper but lacks amstel
    assert totals["shop"].tolist() == ["idea", "maxi", "lidl"]
    assert totals["complete"].tolist() == [True, True, False]
    lidl = totals.set_index("shop").loc["lidl"]
    assert lidl["n_items"] == 2
    assert lidl["missing"] == ["AMSTEL"]


def test_chain_totals_ignores_beers_without_a_price():
    totals = basket.chain_totals(DAY, {"lav": 1, "unknown": 5})
    assert totals["complete"].all()
    assert totals.set_index("shop").loc["lidl", "total"] == 70


# --- Splits ---------------------------------------------------------------------


def test_cheapest_split_takes_the_minimum_for_every_beer():
    split = basket.cheapest_split(DAY, {"lav": 2, "jelen": 1, "amstel": 1}).set_index("slug")
    assert split.loc["lav", "shop"] == "lidl"
    assert split.loc["jelen", "shop"] == "maxi"
    assert split.loc["amstel", "shop"] == "idea"
    assert split["line"].sum() == 2 * 70 + 50 + 85


def test_cheapest_split_breaks_ties_toward_the_preferred_chain():
    day = day_prices([("lav", "lidl", 70), ("lav", "maxi", 70)])
    assert basket.cheapest_split(day, {"lav": 1}, prefer="maxi")["shop"].item() == "maxi"
    assert basket.cheapest_split(day, {"lav": 1}, prefer="lidl")["shop"].item() == "lidl"


def test_best_pair_finds_the_cheapest_two_chains_that_cover_everything():
    pair = basket.best_pair(DAY, {"lav": 1, "jelen": 1, "amstel": 1})
    # Every pair costs 210 here (the full three-chain split costs 205), so the
    # point is: two chains at most, every beer covered, the pair's best price.
    assert set(pair["slug"]) == {"lav", "jelen", "amstel"}
    assert pair["shop"].nunique() <= 2
    assert pair["line"].sum() == 210


def test_best_pair_beats_any_single_chain_when_it_can():
    day = day_prices(
        [
            ("lav", "lidl", 50), ("lav", "maxi", 90),
            ("jelen", "lidl", 90), ("jelen", "maxi", 50),
        ]
    )  # fmt: skip
    pair = basket.best_pair(day, {"lav": 1, "jelen": 1})
    assert pair["line"].sum() == 100
    assert set(pair["shop"]) == {"lidl", "maxi"}


def test_best_pair_is_empty_when_no_two_chains_cover_the_basket():
    day = day_prices([("a", "x", 1), ("b", "y", 1), ("c", "z", 1)])
    assert basket.best_pair(day, {"a": 1, "b": 1, "c": 1}).empty
