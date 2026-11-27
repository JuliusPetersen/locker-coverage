"""Every number written into the page prose must match the build output."""
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "public" / "data"
pytestmark = pytest.mark.skipif(not (DATA / "summary.json").exists(), reason="run src/build.py first")


def _page():
    return (ROOT / "public" / "index.html").read_text()


def _fmt(n):
    return f"{n:,}"


def test_headline_numbers_match_summary():
    s = json.loads((DATA / "summary.json").read_text())
    page = _page()
    c = s["coverage"]
    curve = {p["sites"]: p for p in s["curve"]}
    expected = [
        f"{c['amazon_500']}%", f"{c['dhl_group_500']}%", f"{c['amazon_1000']}%", f"{c['dhl_group_1000']}%",
        _fmt(s["dhl_group_machines_osm"]), _fmt(s["amazon_lockers_osm"]), _fmt(s["candidates"]),
        f"to {curve[2000]['pct']}%", _fmt(s["top2000_category_mix"]["Supermarket"]),
        str(s["top2000_category_mix"]["Drugstore"]), str(s["top2000_category_mix"]["Fuel station"]),
        str(s["amazon_hosts"]["Fuel station"]), str(s["amazon_host_chains"]["Shell"]),
        f"{round(curve[500]['people_added'] / 1e6, 1)} million",
        f"{round(s['top2000_share_in_chains_100plus'])}% belong", f"{s['amazon_plus_mapped_myflexbox_500']}% of residents",
        _fmt(s["median_people_per_machine"]["amazon"]), _fmt(s["median_people_per_machine"]["dhl_group"]),
        str(s["amazon_hosts"]["No mapped host"]) + " more have no host",
    ]
    missing = [e for e in expected if e not in page]
    assert not missing, missing


def test_city_and_share_numbers():
    s = json.loads((DATA / "summary.json").read_text())
    d = json.loads((DATA / "districts.json").read_text())
    page = _page()
    for city in ("Hamburg", "München", "Berlin"):
        v = s["cities"][city]
        assert f"{v['amazon_500']}%" in page, city
    for city in ("Hamburg", "München"):
        assert f"{s['cities'][city]['dhl_500']}%" in page, city
    fuel_share = round(100 * s["amazon_hosts"]["Fuel station"] / s["amazon_lockers_osm"])
    assert f"<b>{fuel_share}%</b>" in page
    none = [x for x in d if x["amazon_lockers"] == 0]
    assert f"<b>{len(none)}</b>" in page and f"of {len(d)} districts" in page
    assert f"{round(sum(x['pop'] for x in none) / 1e6, 1)} million" in page
    myflex_share = round(100 * 2000 / (2000 + s["amazon_lockers_osm"]))
    assert f"about {myflex_share}%" in page
