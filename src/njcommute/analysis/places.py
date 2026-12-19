"""Where sweeps start from: every NJ town, or the candidate homes in data/homes.csv."""
from __future__ import annotations
import pandas as pd
from ..config import PATHS
from ..network.towns import TownLocator
from ..sources.geocode import Geocoder
from .sweep import Place


def towns(name_filter: str | None = None) -> list[Place]:
    """One point per municipality (ESTIMATE: big townships have homes far from it)."""
    t = TownLocator().table
    return [Place("town", i, r["name"], r.lat, r.lon, {"county": r.county, "population": r.population})
            for i, r in t.iterrows() if not name_filter or name_filter.lower() in r["name"].lower()]


def homes(csv=PATHS.homes_csv) -> tuple[list[Place], list[str]]:
    """homes.csv: address,zip,price,beds,baths,taxes,notes[,lat,lon]. Returns (places, not_found)."""
    df = pd.read_csv(csv, dtype={"zip": str})
    need = [i for i, r in df.iterrows() if "lat" not in df or pd.isna(r.get("lat"))]
    found = dict(zip(need, Geocoder().lookup([(df.address[i], df.zip[i]) for i in need])))
    loc, out, missing = TownLocator(), [], []
    for i, r in df.iterrows():
        ll = found.get(i, (r.get("lat"), r.get("lon")))
        if ll is None: missing.append(r.address); continue
        extra = {k: (None if pd.isna(r[k]) else r[k]) for k in df.columns if k not in ("address", "lat", "lon")}
        extra["town"] = loc.town(*ll)
        out.append(Place("home", i, r.address, ll[0], ll[1], extra))
    return out, missing
