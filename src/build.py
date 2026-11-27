"""Build every number on the page and the Excel workbook from cached public data.

Inputs (in .cache/, see README for how to download them):
  osm_lockers_de.json   Overpass export of amenity=parcel_locker in Germany
  osm_hosts_de.json     Overpass export of supermarkets, drugstores, DIY stores, fuel, railway stations
  Zensus2022_Bevoelkerungszahl_100m-Gitter.csv   Destatis, population per 100 m cell
  DE_VG250.gpkg         BKG district boundaries
Outputs:
  public/data/summary.json, public/data/districts.json, public/data/chains.json
  public/downloads/amazon-24-7-pickup-reach-germany.xlsx
"""
import json
import pathlib
import sys
import time

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.spatial import cKDTree

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from networks import CATEGORY_LABEL, OWNER, host_category, host_chain, locker_network  # noqa: E402
from siting import cells_within, covered_mask, greedy_max_coverage, set_gain  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
OUT = ROOT / "public" / "data"
RADII = (500, 1000)
R = 500                 # main radius: about a 6 to 8 minute walk, straight line
HOST_SNAP = 50          # a host within 50 m of a machine counts as already hosting it
MAX_PICKS = 3000
MIN_CHAIN_SITES = 100
CITIES = {"02000": "Hamburg", "09162": "München", "05111": "Düsseldorf", "11000": "Berlin"}

_to3035 = Transformer.from_crs(4326, 3035, always_xy=True)


def log(*a):
    print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)


def _points(elements):
    for e in elements:
        lat = e.get("lat", e.get("center", {}).get("lat"))
        lon = e.get("lon", e.get("center", {}).get("lon"))
        if lat is None or lon is None:
            continue
        yield e, lat, lon


def load_lockers():
    d = json.loads((CACHE / "osm_lockers_de.json").read_text())
    rows = [(e["type"][0] + str(e["id"]), locker_network(e["tags"]), lat, lon) for e, lat, lon in _points(d["elements"])]
    df = pd.DataFrame(rows, columns=["osm", "net", "lat", "lon"])
    df["owner"] = df.net.map(OWNER)
    df["x"], df["y"] = _to3035.transform(df.lon.values, df.lat.values)
    return df, d["osm3s"]["timestamp_osm_base"]


def load_hosts():
    d = json.loads((CACHE / "osm_hosts_de.json").read_text())
    rows = []
    for e, lat, lon in _points(d["elements"]):
        cat = host_category(e["tags"])
        if cat is None:
            continue
        t = e["tags"]
        street = " ".join(v for v in (t.get("addr:street", ""), t.get("addr:housenumber", "")) if v)
        town = " ".join(v for v in (t.get("addr:postcode", ""), t.get("addr:city", "")) if v)
        rows.append((e["type"][0] + str(e["id"]), cat, host_chain(t, cat), t.get("name", ""),
                     ", ".join(v for v in (street, town) if v), t.get("opening_hours", ""), lat, lon))
    df = pd.DataFrame(rows, columns=["osm", "category", "chain", "name", "address", "opening_hours", "lat", "lon"])
    df["x"], df["y"] = _to3035.transform(df.lon.values, df.lat.values)
    # the same store mapped as node and as building: keep one per chain within 30 m
    df["gx"], df["gy"] = (df.x // 30).astype(int), (df.y // 30).astype(int)
    df = df.drop_duplicates(["chain", "gx", "gy"]).drop(columns=["gx", "gy"]).reset_index(drop=True)
    return df


def load_grid():
    g = pd.read_csv(CACHE / "Zensus2022_Bevoelkerungszahl_100m-Gitter.csv", sep=";", usecols=[1, 2, 3])
    g.columns = ["x", "y", "pop"]
    g = g[g["pop"] > 0].reset_index(drop=True)
    kreise = gpd.read_file(CACHE / "DE_VG250.gpkg", layer="vg250_krs")
    kreise = kreise[kreise.GF == 4][["AGS", "GEN", "BEZ", "geometry"]].to_crs(3035)
    cache = CACHE / "grid_kreis.npy"
    if cache.exists() and len(np.load(cache, allow_pickle=True)) == len(g):
        g["ags"] = np.load(cache, allow_pickle=True)
    else:
        log("assigning", len(g), "cells to districts")
        pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(g.x, g.y), crs=3035)
        j = gpd.sjoin(pts, kreise, how="left", predicate="within")
        j = j[~j.index.duplicated()]
        g["ags"] = j["AGS"].values
        # cells whose centre falls just outside a coastline polygon: nearest district
        miss = g.ags.isna()
        if miss.any():
            near = gpd.sjoin_nearest(pts[miss.values], kreise, how="left")
            near = near[~near.index.duplicated()]
            g.loc[miss, "ags"] = near["AGS"].values
        np.save(cache, g.ags.values.astype(object))
    return g, kreise.drop(columns="geometry")


def pct(part, whole):
    return round(100.0 * part / whole, 1) if whole else 0.0


def main():
    lockers, osm_ts = load_lockers()
    hosts = load_hosts()
    grid, kreise = load_grid()
    cell_xy = grid[["x", "y"]].values
    pop = grid["pop"].values.astype(float)
    total = pop.sum()
    log("cells", len(grid), "people", int(total), "lockers", len(lockers), "hosts", len(hosts))

    groups = {
        "amazon": lockers[lockers.owner == "Amazon"],
        "dhl_group": lockers[lockers.owner == "DHL Group"],
        "dhl_packstation": lockers[lockers.net == "dhl"],
        "myflexbox_deinfach": lockers[lockers.net.isin(["myflexbox", "deinfach"])],
        "gls_dpd": lockers[lockers.owner == "GLS/DPD"],
    }
    cov = {}
    for key, df in groups.items():
        for r in RADII:
            cov[(key, r)] = covered_mask(cell_xy, df[["x", "y"]].values, r)

    # --- candidate hosts ---------------------------------------------------------
    host_xy = hosts[["x", "y"]].values
    hosts["has_amazon"] = covered_mask(host_xy, groups["amazon"][["x", "y"]].values, HOST_SNAP)
    hosts["has_dhl_group"] = covered_mask(host_xy, groups["dhl_group"][["x", "y"]].values, HOST_SNAP)
    # where Amazon's own lockers stand today: nearest candidate host within 50 m
    amz_xy = groups["amazon"][["x", "y"]].values
    d_h, i_h = cKDTree(host_xy).query(amz_xy, k=1)
    amz_host = np.where(d_h <= HOST_SNAP, hosts.category.map(CATEGORY_LABEL).values[i_h], "No mapped host")
    amz_chain = np.where(d_h <= HOST_SNAP, hosts.chain.values[i_h], "No mapped host")
    amazon_hosts = pd.Series(amz_host).value_counts().to_dict()
    amazon_host_chains = pd.Series(amz_chain).value_counts().head(8).to_dict()
    cand = hosts[~hosts.has_amazon].reset_index(drop=True)
    site_cells = cells_within(cell_xy, cand[["x", "y"]].values, R)
    base = cov[("amazon", R)]
    log("candidates", len(cand), "running greedy")
    picks = greedy_max_coverage(pop, site_cells, base, MAX_PICKS)
    gains = np.array([g for _, g in picks])
    curve = [{"sites": 0, "pct": pct(pop[base].sum(), total)}]
    cum = pop[base].sum()
    for i, g in enumerate(gains, 1):
        cum += g
        if i in (100, 250, 500, 750, 1000, 1500, 2000, 2500, 3000) or i == len(gains):
            curve.append({"sites": i, "pct": pct(cum, total), "people_added": int(cum - pop[base].sum())})
    pick_idx = [j for j, _ in picks]
    picked = cand.iloc[pick_idx].copy()
    picked["rank"] = np.arange(1, len(picked) + 1)
    picked["people_added"] = gains.round().astype(int)
    # district of each pick, from the cell it sits in
    _, near_cell = cKDTree(cell_xy).query(picked[["x", "y"]].values, k=1)
    picked["ags"] = grid.ags.values[near_cell]

    # --- chains --------------------------------------------------------------------
    chains = []
    counts = cand.chain.value_counts()
    for chain, n in counts.items():
        if n < MIN_CHAIN_SITES or chain.startswith("Other"):
            continue
        idx = np.flatnonzero(cand.chain.values == chain)
        sub_cells = [site_cells[i] for i in idx]
        all_gain = set_gain(pop, sub_cells, base, range(len(sub_cells)))
        best = greedy_max_coverage(pop, sub_cells, base, 200)
        best_gain = sum(g for _, g in best)
        cat = cand.category.values[idx[0]]
        chains.append({
            "chain": chain, "category": CATEGORY_LABEL[cat], "sites": int(n),
            "people_all_sites": int(all_gain), "people_per_site_all": int(all_gain / n),
            "people_best_200": int(best_gain), "people_per_site_best_200": int(best_gain / max(len(best), 1)),
            "share_hosting_dhl_group": pct(hosts[(hosts.chain == chain)].has_dhl_group.sum(),
                                           (hosts.chain == chain).sum()),
            "in_top_2000": int((picked.head(2000).chain == chain).sum()),
        })
    chains.sort(key=lambda c: -c["people_best_200"])
    cat_mix = (picked.head(2000).category.map(CATEGORY_LABEL).value_counts()).to_dict()

    # --- districts -----------------------------------------------------------------
    df = pd.DataFrame({"ags": grid.ags.values, "pop": pop})
    for key in ("amazon", "dhl_group"):
        for r in RADII:
            df[f"{key}_{r}"] = pop * cov[(key, r)]
    agg = df.groupby("ags").sum()
    top2000 = picked.head(2000)
    # per-machine reach: residents within 500 m of each machine (median), to separate count from placement
    def median_reach(df):
        cells = cells_within(cell_xy, df[["x", "y"]].values, R)
        return int(np.median([pop[i].sum() for i in cells]))
    per_machine = {"amazon": median_reach(groups["amazon"]), "dhl_group": median_reach(groups["dhl_group"])}
    amz_mfb = pd.concat([groups["amazon"], groups["myflexbox_deinfach"][lockers.loc[groups["myflexbox_deinfach"].index, "net"] == "myflexbox"]])
    amz_plus_mfb_500 = pct(pop[covered_mask(cell_xy, amz_mfb[["x", "y"]].values, R)].sum(), total)
    chain_share_top2000 = pct((~top2000.chain.str.startswith("Other")).sum(), len(top2000))
    shortlists = {}
    for ags, city in (("02000", "Hamburg"), ("09162", "München")):
        sub = picked[picked.ags == ags].head(50)
        shortlists[city] = sub[["rank", "chain", "category", "name", "address", "opening_hours", "has_dhl_group",
                                "people_added", "lat", "lon"]].copy()
    add = top2000.groupby("ags").agg(new_sites=("rank", "size"), new_people=("people_added", "sum"))
    best_chain = top2000.groupby("ags").chain.agg(lambda s: s.value_counts().index[0])
    lockers_ags = grid.ags.values[cKDTree(cell_xy).query(lockers[["x", "y"]].values, k=1)[1]]
    n_amz = pd.Series(lockers_ags[lockers.owner.values == "Amazon"]).value_counts()
    n_dhl = pd.Series(lockers_ags[lockers.owner.values == "DHL Group"]).value_counts()
    districts = []
    for _, k in kreise.iterrows():
        if k.AGS not in agg.index:
            continue
        a = agg.loc[k.AGS]
        districts.append({
            "ags": k.AGS, "name": k.GEN, "type": k.BEZ, "pop": int(a["pop"]),
            "amazon_lockers": int(n_amz.get(k.AGS, 0)), "dhl_group_machines": int(n_dhl.get(k.AGS, 0)),
            "amazon_500": pct(a.amazon_500, a["pop"]), "amazon_1000": pct(a.amazon_1000, a["pop"]),
            "dhl_500": pct(a.dhl_group_500, a["pop"]), "dhl_1000": pct(a.dhl_group_1000, a["pop"]),
            "gap_500": round(pct(a.dhl_group_500, a["pop"]) - pct(a.amazon_500, a["pop"]), 1),
            "new_sites_top2000": int(add.new_sites.get(k.AGS, 0)) if k.AGS in add.index else 0,
            "new_people_top2000": int(add.new_people.get(k.AGS, 0)) if k.AGS in add.index else 0,
            "best_chain": best_chain.get(k.AGS, ""),
        })
    districts.sort(key=lambda d: -d["pop"])

    nat = {f"{key}_{r}": pct(pop[cov[(key, r)]].sum(), total) for key in groups for r in RADII}
    counts_osm = lockers.net.value_counts().to_dict()
    summary = {
        "as_of": "2026-11-26", "osm_timestamp": osm_ts, "people": int(total), "amazon_people_500": int(pop[base].sum()), "cells": int(len(grid)),
        "radius_m": R, "coverage": nat, "osm_locker_counts": counts_osm,
        "amazon_lockers_osm": int(len(groups["amazon"])),
        "dhl_group_machines_osm": int(len(groups["dhl_group"])),
        "candidates": int(len(cand)), "curve": curve,
        "amazon_hosts": amazon_hosts, "amazon_host_chains": amazon_host_chains,
        "top2000_people_added": int(gains[:2000].sum()), "top2000_category_mix": cat_mix,
        "top2000_share_hosting_dhl_group": pct(top2000.has_dhl_group.sum(), len(top2000)),
        "top2000_share_in_chains_100plus": chain_share_top2000,
        "median_people_per_machine": per_machine, "amazon_plus_mapped_myflexbox_500": amz_plus_mfb_500,
        "shortlist_sizes": {k: int(len(v)) for k, v in shortlists.items()},
        "cities": {name: next(d for d in districts if d["ags"] == ags) for ags, name in CITIES.items()},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    (OUT / "districts.json").write_text(json.dumps(districts, ensure_ascii=False))
    (OUT / "chains.json").write_text(json.dumps(chains, ensure_ascii=False, indent=1))
    picked.to_pickle(CACHE / "picked.pkl")
    log("summary", json.dumps({k: summary[k] for k in ("coverage", "curve", "top2000_people_added",
                                                         "top2000_category_mix", "top2000_share_hosting_dhl_group")}))
    log("chains", json.dumps(chains[:12], ensure_ascii=False))
    from workbook import write_workbook
    write_workbook(ROOT / "public" / "downloads" / "amazon-24-7-pickup-reach-germany.xlsx",
                   summary, districts, chains, picked, shortlists)
    log("done")


if __name__ == "__main__":
    main()
