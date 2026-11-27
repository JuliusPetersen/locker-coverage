import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from networks import OWNER, host_category, host_chain, locker_network  # noqa: E402
from siting import cells_within, covered_mask, greedy_max_coverage, set_gain  # noqa: E402


# --- network classification -------------------------------------------------

@pytest.mark.parametrize("tags,expected", [
    ({"brand": "Amazon Locker", "operator": "Amazon"}, "amazon"),
    ({"brand": "Amazon Hub"}, "amazon"),
    ({"brand": "DHL Packstation", "operator": "DHL"}, "dhl"),
    ({"name": "Poststation"}, "dhl"),
    ({"operator": "Deutsche Post AG"}, "dhl"),
    ({"brand": "myflexbox", "operator": "DHL"}, "myflexbox"),  # bought by DHL, still its own network
    ({"brand": "MYFLEXBOX"}, "myflexbox"),
    ({"brand": "Amazon Locker", "operator": "MYFLEXBOX Germany GmbH"}, "myflexbox"),
    ({"brand": "Dein Fach"}, "deinfach"),
    ({"brand": "DeinFach"}, "deinfach"),
    ({"brand": "inboxx"}, "inboxx"),
    ({"brand": "DPD Pickup Station"}, "inboxx"),
    ({"brand": "Hermes"}, "hermes"),
    ({"brand": "Bauhaus"}, "other"),
    ({}, "other"),
])
def test_locker_network(tags, expected):
    assert locker_network(tags) == expected


def test_owner_after_acquisition():
    assert OWNER["myflexbox"] == "DHL Group"
    assert OWNER["deinfach"] == "DHL Group"
    assert OWNER["amazon"] == "Amazon"


def test_dpd_word_boundary():
    # "gls" inside another word must not count as GLS
    assert locker_network({"name": "Paketbox Uglsdorf"}) == "other"


@pytest.mark.parametrize("tags,cat,chain", [
    ({"shop": "supermarket", "brand": "REWE"}, "supermarket", "Rewe"),
    ({"shop": "supermarket", "brand": "Aldi Süd"}, "supermarket", "Aldi Süd"),
    ({"shop": "supermarket", "brand": "ALDI Nord"}, "supermarket", "Aldi Nord"),
    ({"shop": "supermarket", "brand": "Netto Marken-Discount"}, "supermarket", "Netto Marken-Discount"),
    ({"shop": "supermarket", "name": "Dorfladen"}, "supermarket", "Other supermarket"),
    ({"shop": "chemist", "brand": "dm"}, "chemist", "dm"),
    ({"shop": "chemist", "brand": "Müller"}, "chemist", "Müller"),
    ({"amenity": "fuel", "brand": "Aral"}, "fuel", "Aral"),
    ({"railway": "station", "operator": "DB Station&Service AG"}, "station", "Deutsche Bahn station"),
])
def test_host_chain(tags, cat, chain):
    assert host_category(tags) == cat
    assert host_chain(tags, cat) == chain


def test_not_a_host():
    assert host_category({"railway": "station", "station": "subway"}) is None
    assert host_category({"railway": "station", "subway": "yes"}) is None
    assert host_category({"shop": "bakery"}) is None
    assert host_category({}) is None


# --- siting -------------------------------------------------------------------

def _line_grid():
    # 10 cells on a line, 100 m apart, 10 people each
    xy = np.array([[i * 100.0, 0.0] for i in range(10)])
    w = np.full(10, 10.0)
    return xy, w


def test_covered_mask_radius_is_inclusive():
    xy, _ = _line_grid()
    m = covered_mask(xy, np.array([[0.0, 0.0]]), 200)
    assert m.tolist() == [True, True, True] + [False] * 7


def test_covered_mask_no_points():
    xy, _ = _line_grid()
    assert not covered_mask(xy, np.empty((0, 2)), 500).any()


def test_greedy_picks_best_then_skips_overlap():
    xy, w = _line_grid()
    sites = np.array([[100.0, 0.0], [150.0, 0.0], [800.0, 0.0]])
    sc = cells_within(xy, sites, 100)
    picks = greedy_max_coverage(w, sc, np.zeros(10, bool), k=3)
    # site 0 covers cells 0,1,2 (30); site 1 covers 1,2 (20) which overlap; site 2 covers 7,8,9
    assert [p[0] for p in picks][:2] in ([0, 2], [2, 0])
    assert sum(p[1] for p in picks) == 60.0


def test_greedy_respects_already_covered():
    xy, w = _line_grid()
    sites = np.array([[0.0, 0.0], [900.0, 0.0]])
    sc = cells_within(xy, sites, 100)
    already = np.zeros(10, bool)
    already[:2] = True
    picks = greedy_max_coverage(w, sc, already, k=1)
    assert picks == [(1, 20.0)]


def test_greedy_stops_when_nothing_to_gain():
    xy, w = _line_grid()
    sc = cells_within(xy, np.array([[0.0, 0.0]]), 100)
    picks = greedy_max_coverage(w, sc, np.ones(10, bool), k=5)
    assert picks == []


def test_greedy_rejects_bad_mask():
    with pytest.raises(ValueError):
        greedy_max_coverage(np.ones(3), [np.array([0])], np.zeros(2, bool), 1)


def test_set_gain_counts_union_once():
    xy, w = _line_grid()
    sc = cells_within(xy, np.array([[100.0, 0.0], [150.0, 0.0]]), 100)
    assert set_gain(w, sc, np.zeros(10, bool), [0, 1]) == 30.0
