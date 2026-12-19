"""Station parking: load data/reference/station_parking.csv (one row per lot, from NJ TRANSIT
station pages) and decide, for a given home town, whether and how you can park at each station.

Stations without data are UNVERIFIED: allowed under policy 'open', excluded under 'known'.
"""
from __future__ import annotations
import sqlite3
from dataclasses import dataclass
import pandas as pd
from ..config import PATHS, RULES
from ..network.towns import TownLocator

# CSV station name -> GTFS stop name(s) when they differ
ALIAS = {"CONVENT STATION": ["CONVENT"], "PRINCETON JUNCTION": ["PRINCETON JCT."],
         "SECAUCUS JUNCTION": ["SECAUCUS LOWER LEVEL", "SECAUCUS UPPER LEVEL"],
         "MONTCLAIR STATE UNIVERSITY": ["MSU"]}
GARAGE_PARK_MIN = 8          # ESTIMATE: big garages take longer than surface lots (default 6)
GARAGE_OWNERS = {"Edison Properties"}


def build(db_path=PATHS.db, csv=PATHS.parking_csv, towns: TownLocator | None = None):
    towns = towns or TownLocator()
    db = sqlite3.connect(db_path)
    lots = pd.read_csv(csv)
    stops = pd.read_sql("select id stop_id, name, lat, lon from stops where mode='rail'", db)
    rows = []
    for station, g in lots.groupby("station"):
        for name in ALIAS.get(station, [station]):
            for s in stops[stops.name == name].itertuples():
                rows.append(dict(
                    stop_id=s.stop_id, station=station, town=towns.town(s.lat, s.lon), spaces=int(g.spaces.sum()),
                    res_daily=g.daily_res.min(), nonres_daily=g.daily_nonres.min(),
                    res_permit=int(g.permit_res.notna().any() or g.daily_res.notna().any()),
                    nonres_permit=int(g.permit_nonres.notna().any()),
                    park_min=GARAGE_PARK_MIN if set(g.owner) & GARAGE_OWNERS else RULES.park_s // 60,
                    notes="; ".join(f"lot {r.lot}: {r.notes}" for r in g.itertuples() if isinstance(r.notes, str)),
                    source=g.source_url.iloc[0], retrieved=g.retrieved.max()))
    missing = set(lots.station) - {r["station"] for r in rows}
    if missing: raise ValueError(f"no GTFS stop for parking stations {missing}")
    lots.to_sql("parking_lot", db, if_exists="replace", index=False)
    pd.DataFrame(rows).to_sql("station_parking", db, if_exists="replace", index=False)
    db.commit()
    return len(rows)


@dataclass(frozen=True)
class ParkingOption:
    seconds: float          # time to park; inf = not available for a morning commuter
    note: str


class ParkingRules:
    def __init__(self, db: sqlite3.Connection, policy: str = RULES.parking_policy):
        self.policy = policy
        try:
            cur = db.execute("select * from station_parking")
            cols = [c[0] for c in cur.description]
            self.by_stop = {r[0]: dict(zip(cols, r)) for r in cur}
        except sqlite3.OperationalError:
            self.by_stop = {}

    def option(self, stop_id: str, home_town: str | None) -> ParkingOption:
        p = self.by_stop.get(stop_id)
        if p is None:
            ok = self.policy == "open"
            return ParkingOption(RULES.park_s if ok else float("inf"), "parking UNVERIFIED" if ok else "")
        resident = p["town"] == home_town
        who = "resident" if resident else "non-resident"
        daily = p["res_daily"] if resident else p["nonres_daily"]
        if daily is not None and daily == daily:
            return ParkingOption(p["park_min"] * 60, f"{who} daily ${daily:g}")
        if p["res_permit"] if resident else p["nonres_permit"]:
            return ParkingOption(p["park_min"] * 60, f"{who} permit needed (check waitlist)")
        return ParkingOption(float("inf"), f"no {who} parking")
