"""Offline geocoding against address points (sources.overture.fetch_addresses).
Exact house number + normalised street + ZIP. No fuzzy guessing: unmatched -> None."""
from __future__ import annotations
import re
import pyarrow.compute as pc, pyarrow.parquet as pq
from ..config import PATHS

ABBR = {"dr": "drive", "rd": "road", "st": "street", "ave": "avenue", "av": "avenue", "ln": "lane",
        "ct": "court", "pl": "place", "blvd": "boulevard", "ter": "terrace", "terr": "terrace",
        "cir": "circle", "pkwy": "parkway", "hwy": "highway", "trl": "trail", "sq": "square",
        "n": "north", "s": "south", "e": "east", "w": "west", "mt": "mount", "tpke": "turnpike"}
SYNONYMS = {"6th avenue": "avenue of the americas", "sixth avenue": "avenue of the americas"}


def normalise_street(street: str) -> str:
    words = re.sub(r"[^a-z0-9 ]", " ", str(street).lower()).split()
    s = " ".join(ABBR.get(w, w) for w in words)
    s = re.sub(r"\bave of\b", "avenue of", s)
    return SYNONYMS.get(s, s)


def split_address(address: str) -> tuple[str, str] | None:
    m = re.match(r"\s*(\d+[A-Za-z]?)\s*,?\s+(.*)", address)
    return (m.group(1), normalise_street(m.group(2))) if m else None


class Geocoder:
    def __init__(self, path=PATHS.addresses):
        self.path = path

    def lookup(self, items: list[tuple[str, str | None]]) -> list[tuple[float, float] | None]:
        """items: (street address, ZIP or None) -> (lat, lon), or None if not found or ambiguous
        (same number + street in several places more than 500 m apart, when no ZIP is given)."""
        parsed = [(split_address(a), str(z).zfill(5) if z else None) for a, z in items]
        nums = sorted({p[0] for p, _ in parsed if p})
        t = pq.read_table(self.path, filters=pc.field("number").isin(nums),
                          columns=["number", "street", "postcode", "lat", "lon"]).to_pandas()
        t["street_n"] = t.street.map(normalise_street)
        out = []
        for p, z in parsed:
            if not p: out.append(None); continue
            m = t[(t.number.str.strip() == p[0]) & (t.street_n == p[1]) & ((t.postcode == z) if z else True)]
            if m.empty or (m.lat.max() - m.lat.min()) * 110540 > 500 or (m.lon.max() - m.lon.min()) * 84800 > 500:
                out.append(None)
            else:
                out.append((float(m.lat.mean()), float(m.lon.mean())))
        return out
