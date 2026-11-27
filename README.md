# Who in Germany can walk to a 24/7 parcel locker, and who owns it

Amazon's own lockers put 5.2% of people in Germany within 500 m. DHL Group machines reach at least 28.9%. Since 1 October 2026 DHL Group also owns myflexbox, the open locker network Amazon joined in July. This repository measures that gap for all 401 districts and ranks the host partners that would close it fastest.

Live page: https://locker-coverage.bot-pulse.workers.dev (not deployed yet)

## What it does

- Counts how many residents live within 500 m and 1 km (straight line) of an Amazon-owned locker and of a DHL Group machine, using the Zensus 2022 100 m population grid.
- Ranks 65,121 candidate host sites (supermarkets, drugstores, DIY stores, fuel stations, railway stations; U-Bahn and tram stops excluded) by how many uncovered people each would add, with a greedy maximal covering search.
- Repeats the ranking inside each chain, so a program manager can compare host partners, and flags stores that already host a DHL Group machine.
- Writes an Excel workbook with all districts, the chain ranking, the ranked sites with addresses, top-50 shortlists for Hamburg and Munich, and a scenario sheet with dropdowns that uses SUMIFS and INDEX/MATCH.

## What changed while building it

The first version treated the DHL deal as a threat to Amazon's lockers. Reading the press releases again, both sides say the open model stays, so the page now describes exposure and options instead.

The bigger change came from the data. I expected the best new sites to look like the existing ones. They don't. 685 of Amazon's 1,513 mapped lockers stand at fuel stations, while 1,509 of the best 2,000 new sites are supermarkets and only 226 are fuel stations. Fuel stations may be a deliberate choice for pickup by car. For walking distance, supermarkets and drugstores do more per locker.

A data check also changed the counts. Three myflexbox stations were tagged with the Amazon brand in OpenStreetMap. They now count as myflexbox, and a test covers it.

## Decisions and trade-offs

- **Straight-line distance.** Simple, fast and transparent. Walking routes would lower every number, Amazon's and DHL's alike.
- **Greedy instead of an exact solver.** It is guaranteed to reach at least 63% of the optimum and is easy to explain. With 65,121 sites and 3 million cells an exact model adds little for a first look.
- **No myflexbox location data.** OpenStreetMap maps only about 378 of roughly 2,000 stations. I didn't use myflexbox's own map data because I found no terms that allow reuse, so the myflexbox share uses published counts.
- **People, not customers.** Amazon has order density per postcode. The model runs the same way on it.

## Not validated yet

- Whether fuel-station hosting was a deliberate choice for drive-by pickup.
- Whether the top chains would host Amazon lockers, or have exclusive deals with DHL.
- How many myflexbox stations are live for Amazon today.
- Nobody in Amazon's out-of-home team has seen this yet.

## Run it

```
python3 -m venv .venv && .venv/bin/pip install pandas numpy scipy shapely pyproj geopandas pyogrio openpyxl pillow pytest
```

Put the inputs in `.cache/`:
- `osm_lockers_de.json` and `osm_hosts_de.json`: Overpass exports, queries in `src/queries.md`
- `Zensus2022_Bevoelkerungszahl_100m-Gitter.csv` from https://www.destatis.de/static/DE/zensus/gitterdaten/Zensus2022_Bevoelkerungszahl.zip
- `DE_VG250.gpkg` from https://daten.gdz.bkg.bund.de/produkte/vg/vg250_ebenen_0101/aktuell/vg250_01-01.utm32s.gpkg.ebenen.zip

```
.venv/bin/python src/build.py   # numbers, JSON for the page, Excel workbook (about 1 minute)
.venv/bin/python src/maps.py    # the two maps
.venv/bin/python -m pytest -q   # 36 tests, including that every number in the page prose matches the build
```

## Sources and licences

Population: Zensus 2022, Destatis, dl-de/by-2-0. Districts: © BKG 2026, dl-de/by-2-0. Lockers and host sites: © OpenStreetMap contributors, ODbL 1.0. The ranked site list in the workbook is a derived database under ODbL. Company facts are linked on the page.

Code: MIT.

## Author

Julius Petersen, MSc student at Nova SBE in Lisbon. [LinkedIn](https://www.linkedin.com/in/julius-petersen-is). Built with Claude Code. The questions, checks and conclusions are mine.

Independent work on public data. Not affiliated with, commissioned by or endorsed by Amazon, DHL Group or myflexbox.
