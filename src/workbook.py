"""Excel workbook for the team: district table, chain ranking, ranked sites and a scenario sheet.

The scenario sheet uses formulas (SUMIFS, INDEX/MATCH, COUNTIFS) so it stays live when someone
changes the input cells. Excel recalculates on open.
"""
import pathlib

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.workbook.properties import CalcProperties

HEAD = Font(bold=True)
INPUT = PatternFill("solid", fgColor="FFF2CC")


def _table(ws, name, header, rows, widths=None):
    ws.append(header)
    for r in rows:
        ws.append(r)
    ref = f"A1:{get_column_letter(len(header))}{len(rows) + 1}"
    t = Table(displayName=name, ref=ref)
    t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
    ws.add_table(t)
    ws.freeze_panes = "A2"
    for i, w in enumerate(widths or [], 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def write_workbook(path, summary, districts, chains, picked):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    wb.calculation = CalcProperties(fullCalcOnLoad=True)

    ws = wb.active
    ws.title = "Read me"
    lines = [
        ("24/7 pickup reach in Germany: Amazon-owned lockers vs DHL Group machines", True),
        (f"As of {summary['as_of']}. OpenStreetMap data from {summary['osm_timestamp'][:10]}.", False),
        ("Independent analysis by Julius Petersen (MSc student, Nova SBE). Not affiliated with or endorsed by Amazon.", False),
        ("", False),
        ("Definitions", True),
        ("Reach = share of residents whose 100 m Zensus cell centre is within the radius (straight line) of a machine.", False),
        ("Main radius 500 m (about a 6 to 8 minute walk); 1,000 m shown as a second threshold.", False),
        ("DHL Group = DHL Packstation, Poststation, DeinFach and myflexbox (owned by DHL Group since 1 Oct 2026).", False),
        ("Candidate hosts = supermarkets, drugstores, DIY stores, fuel stations and railway stations in OSM without an Amazon locker within 50 m.", False),
        ("Top sites = greedy maximal-coverage order: each site adds the most residents not yet within 500 m of an Amazon locker or an earlier pick.", False),
        ("", False),
        ("Limits", True),
        ("OSM maps about 1,500 Amazon lockers (close to the 1,486 published by AutomatenWegweiser) but only about two thirds of DHL's ~19,000 machines and ~375 of ~2,000 myflexbox stations. DHL figures are lower bounds.", False),
        ("Amazon Counters (staffed shops) are not included: they have opening hours, the question here is 24/7 pickup.", False),
        ("No demand, utilisation, capacity or cost data. A host chain's willingness and contract terms decide more than geography.", False),
        ("", False),
        ("Sheets", True),
        ("Districts: all 400 districts. Chains: host chains with 100+ candidate sites. Top sites: ranked list. Scenario: change the yellow cells.", False),
        ("", False),
        ("Sources and licences", True),
        ("Population: Zensus 2022, Statistisches Bundesamt (Destatis), dl-de/by-2-0.", False),
        ("District boundaries: © BKG (2026), dl-de/by-2-0, VG250 Stand 01.01.", False),
        ("Lockers and host sites: © OpenStreetMap contributors, ODbL 1.0. The Top sites sheet is a derived database under ODbL.", False),
    ]
    for text, bold in lines:
        ws.append([text])
        if bold:
            ws.cell(ws.max_row, 1).font = HEAD
    ws.column_dimensions["A"].width = 140

    wd = wb.create_sheet("Districts")
    header = ["AGS", "District", "Type", "Residents", "Amazon lockers (OSM)", "DHL Group machines (OSM)",
              "Amazon reach 500 m %", "Amazon reach 1 km %", "DHL Group reach 500 m %", "DHL Group reach 1 km %",
              "Gap 500 m (pp)", "Sites among top 2,000", "Residents added by those sites", "Most frequent chain among them"]
    rows = []
    for i, d in enumerate(districts, 2):
        rows.append([d["ags"], d["name"], d["type"], d["pop"], d["amazon_lockers"], d["dhl_group_machines"],
                     d["amazon_500"], d["amazon_1000"], d["dhl_500"], d["dhl_1000"], f"=I{i}-G{i}",
                     d["new_sites_top2000"], d["new_people_top2000"], d["best_chain"]])
    _table(wd, "Districts", header, rows, [8, 28, 18, 12, 12, 14, 12, 12, 12, 12, 11, 12, 14, 24])

    wc = wb.create_sheet("Chains")
    header = ["Chain", "Category", "Candidate sites", "Residents added if every site gets a locker",
              "Per site (all)", "Residents added by its best 200 sites", "Per site (best 200)",
              "Share of its sites already hosting a DHL Group machine %", "Sites among overall top 2,000"]
    rows = [[c["chain"], c["category"], c["sites"], c["people_all_sites"], c["people_per_site_all"],
             c["people_best_200"], c["people_per_site_best_200"], c["share_hosting_dhl_group"], c["in_top_2000"]]
            for c in chains]
    _table(wc, "Chains", header, rows, [24, 16, 12, 18, 12, 18, 12, 18, 14])

    wt = wb.create_sheet("Top sites")
    header = ["Rank", "Chain", "Category", "Name in OSM", "Latitude", "Longitude", "AGS", "District",
              "Already hosts a DHL Group machine", "Residents added", "Cumulative residents added",
              "Amazon reach 500 m after this site %"]
    base_people = summary["amazon_people_500"]
    rows = []
    for i, (_, p) in enumerate(picked.iterrows(), 2):
        rows.append([int(p["rank"]), p.chain, p.category, p["name"], round(p.lat, 5), round(p.lon, 5), p.ags,
                     f"=IFERROR(INDEX(Districts[District],MATCH(G{i},Districts[AGS],0)),\"\")",
                     "yes" if p.has_dhl_group else "no", int(p.people_added),
                     f"=SUM($J$2:J{i})", f"=ROUND(100*({base_people:.0f}+K{i})/{summary['people']},2)"])
    _table(wt, "TopSites", header, rows, [7, 22, 13, 30, 10, 10, 8, 24, 12, 12, 14, 14])

    sc = wb.create_sheet("Scenario")
    sc.column_dimensions["A"].width = 58
    sc.column_dimensions["B"].width = 18
    n = len(picked)
    cells = [
        ("New Amazon lockers placed in rank order (max %d)" % n, 2000, True),
        ("Residents added", "=SUMIFS(TopSites[Residents added],TopSites[Rank],\"<=\"&B1)", False),
        ("Amazon reach 500 m today %", summary["curve"][0]["pct"], False),
        ("Amazon reach 500 m after these lockers %",
         f"=ROUND(100*({summary['amazon_people_500']}+B2)/{summary['people']},1)", False),
        ("DHL Group reach 500 m today (lower bound) %", summary["coverage"]["dhl_group_500"], False),
        ("", None, False),
        ("Only one chain: name (see Chains sheet)", chains[0]["chain"] if chains else "", True),
        ("Its sites among the first B1 picks", "=COUNTIFS(TopSites[Chain],B7,TopSites[Rank],\"<=\"&B1)", False),
        ("Residents those sites add", "=SUMIFS(TopSites[Residents added],TopSites[Chain],B7,TopSites[Rank],\"<=\"&B1)", False),
        ("Its best 200 sites on their own add (from Chains)",
         "=IFERROR(INDEX(Chains[Residents added by its best 200 sites],MATCH(B7,Chains[Chain],0)),\"not in list\")", False),
        ("", None, False),
        ("Look up a district by name (e.g. Hamburg, München)", "Hamburg", True),
        ("Amazon reach 500 m %", "=IFERROR(INDEX(Districts[Amazon reach 500 m %],MATCH(B12,Districts[District],0)),\"not found\")", False),
        ("DHL Group reach 500 m %", "=IFERROR(INDEX(Districts[DHL Group reach 500 m %],MATCH(B12,Districts[District],0)),\"not found\")", False),
        ("Sites among top 2,000 in this district", "=IFERROR(INDEX(Districts[Sites among top 2,000],MATCH(B12,Districts[District],0)),\"not found\")", False),
    ]
    for r, (label, value, is_input) in enumerate(cells, 1):
        sc.cell(r, 1, label)
        if value is not None:
            c = sc.cell(r, 2, value)
            c.alignment = Alignment(horizontal="right")
            if is_input:
                c.fill = INPUT
                c.font = HEAD
    sc.cell(17, 1, "Yellow cells are inputs. Everything else is a formula over the other sheets.").font = Font(italic=True)
    wb.move_sheet("Scenario", offset=-3)
    wb.save(path)
