"""Classify OpenStreetMap parcel lockers and candidate host sites.

Pure functions only, so they can be tested without any data download.
"""
import re

# Which network a parcel locker belongs to, from its OSM tags.
# Order matters: a myflexbox station operated by DHL Group since Oct 2026 is still "myflexbox".
_NETWORK_RULES = [
    # myflexbox first: some myflexbox stations are tagged brand=Amazon by mappers
    ("myflexbox", re.compile(r"flexbox")),
    ("amazon", re.compile(r"amazon")),
    ("deinfach", re.compile(r"dein ?fach")),
    ("dhl", re.compile(r"packstation|poststation|\bdhl\b|deutsche post")),
    ("inboxx", re.compile(r"inboxx|\bdpd\b|\bgls\b")),
    ("hermes", re.compile(r"hermes")),
]

# Owner after DHL Group bought myflexbox (1 Oct 2026) and merged it with DeinFach.
OWNER = {
    "amazon": "Amazon",
    "dhl": "DHL Group",
    "myflexbox": "DHL Group",
    "deinfach": "DHL Group",
    "inboxx": "GLS/DPD",
    "hermes": "Hermes",
    "other": "Other",
}


def _text(tags, keys):
    return " ".join(str(tags.get(k, "")) for k in keys).lower()


def locker_network(tags):
    """Return the network key for an amenity=parcel_locker element."""
    s = _text(tags, ("brand", "operator", "name", "network"))
    for key, pattern in _NETWORK_RULES:
        if pattern.search(s):
            return key
    return "other"


# Candidate host sites: places where lockers usually stand (supermarkets, drugstores,
# DIY stores, fuel stations, railway stations). Chains are matched on brand/name.
_CHAINS = [
    # (chain label, category, regex on brand/name/operator)
    ("Edeka", "supermarket", r"\bedeka\b|\be center\b|\bmarktkauf\b"),
    ("Rewe", "supermarket", r"\brewe\b"),
    ("Lidl", "supermarket", r"\blidl\b"),
    ("Aldi Süd", "supermarket", r"aldi s(ü|ue)d"),
    ("Aldi Nord", "supermarket", r"aldi nord|^aldi$"),
    ("Netto Marken-Discount", "supermarket", r"netto marken|^netto$"),
    ("Penny", "supermarket", r"\bpenny\b"),
    ("Kaufland", "supermarket", r"\bkaufland\b"),
    ("Norma", "supermarket", r"\bnorma\b"),
    ("Netto (Dansk)", "supermarket", r"netto.*(dansk|scottie)|dansk supermarked"),
    ("Globus", "supermarket", r"\bglobus\b"),
    ("tegut", "supermarket", r"\btegut\b"),
    ("dm", "chemist", r"^dm\b|dm-drogerie"),
    ("Rossmann", "chemist", r"rossmann"),
    ("Müller", "chemist", r"m(ü|ue)ller"),
    ("Bauhaus", "doityourself", r"\bbauhaus\b"),
    ("Hornbach", "doityourself", r"\bhornbach\b"),
    ("OBI", "doityourself", r"\bobi\b"),
    ("toom", "doityourself", r"\btoom\b"),
    ("Aral", "fuel", r"\baral\b"),
    ("Shell", "fuel", r"\bshell\b"),
    ("Esso", "fuel", r"\besso\b"),
    ("TotalEnergies", "fuel", r"\btotal"),
    ("JET", "fuel", r"\bjet\b"),
    ("Deutsche Bahn station", "station", r"deutsche bahn|\bdb\b|db station"),
]
_CHAIN_RE = [(label, cat, re.compile(rx)) for label, cat, rx in _CHAINS]

CATEGORY_LABEL = {
    "supermarket": "Supermarket",
    "chemist": "Drugstore",
    "doityourself": "DIY store",
    "fuel": "Fuel station",
    "station": "Railway station",
}


def host_category(tags):
    """Return the host category of a candidate site, or None if it isn't one."""
    shop = tags.get("shop")
    if shop in ("supermarket", "chemist", "doityourself"):
        return shop
    if tags.get("amenity") == "fuel":
        return "fuel"
    if tags.get("railway") == "station":
        # U-Bahn, tram and light-rail stops are run by city transit operators, not retail hosts
        if tags.get("station") in ("subway", "light_rail", "tram", "monorail") or tags.get("subway") == "yes":
            return None
        return "station"
    return None


def host_chain(tags, category):
    """Return (chain label) for a candidate site, or 'Other <category>'."""
    s = _text(tags, ("brand", "name", "operator")).strip()
    for label, cat, pattern in _CHAIN_RE:
        if cat == category and pattern.search(s):
            return label
    return "Other " + CATEGORY_LABEL[category].lower()
