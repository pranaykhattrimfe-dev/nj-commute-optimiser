"""Load GTFS feeds (read straight from the zips in data/gtfs) for one service date into SQLite.

Tables: stops(id, name, lat, lon, mode), trips(id, label, mode, nyc), conn(trip, frm, to_, dep, arr)
with one row per hop between consecutive stops, and xfer(frm, to_, sec) walking transfers.
"""
from __future__ import annotations
import io, sqlite3, zipfile, datetime as dt
import pandas as pd
from ..config import FEEDS, NYC_BUS_ROUTES, PATHS, RULES, Feed
from ..network.roads import Roads

SCHEMA = """
drop table if exists stops; drop table if exists trips; drop table if exists conn; drop table if exists xfer;
create table stops(id text primary key, name text, lat real, lon real, mode text);
create table trips(id text primary key, label text, mode text, nyc int);
create table conn(trip text, frm text, to_ text, dep int, arr int);
create table xfer(frm text, to_ text, sec real);
"""


def _read(z: zipfile.ZipFile, name: str, **kw) -> pd.DataFrame | None:
    if name not in z.namelist(): return None
    return pd.read_csv(io.BytesIO(z.read(name)), dtype=str, **kw)


def active_services(z: zipfile.ZipFile, date: str) -> set[str]:
    """calendar.txt weekday ranges, then calendar_dates.txt additions/removals."""
    on: set[str] = set()
    cal = _read(z, "calendar.txt")
    if cal is not None:
        dow = dt.datetime.strptime(date, "%Y%m%d").strftime("%A").lower()
        m = (cal[dow] == "1") & (cal.start_date <= date) & (cal.end_date >= date)
        on |= set(cal[m].service_id)
    cd = _read(z, "calendar_dates.txt")
    if cd is not None:
        cd = cd[cd.date == date]
        on |= set(cd[cd.exception_type == "1"].service_id)
        on -= set(cd[cd.exception_type == "2"].service_id)
    return on


def _secs(s: pd.Series) -> pd.Series:
    p = s.str.split(":", expand=True).astype(int)
    return p[0] * 3600 + p[1] * 60 + p[2]


def load_feed(feed: Feed, date: str):
    z = zipfile.ZipFile(PATHS.gtfs / feed.zip_name)
    trips = _read(z, "trips.txt")
    routes = _read(z, "routes.txt")[["route_id", "route_short_name", "route_long_name"]]
    trips = trips[trips.service_id.isin(active_services(z, date))].merge(routes, on="route_id")
    if feed.route_filter: trips = trips[trips.route_short_name.isin(feed.route_filter)]
    name = trips.route_long_name if feed.mode == "rail" else trips.route_short_name
    trips["label"] = {"rail": "Train ", "bus": "Bus ", "subway": "Subway "}[feed.mode] + name.fillna("")
    trips["nyc"] = (feed.mode != "bus") | trips.route_short_name.isin(NYC_BUS_ROUTES)
    st = _read(z, "stop_times.txt", usecols=["trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence"])
    st = st[st.trip_id.isin(trips.trip_id)].copy()
    st["seq"] = st.stop_sequence.astype(int); st = st.sort_values(["trip_id", "seq"])
    st["arr"] = _secs(st.arrival_time); st["dep"] = _secs(st.departure_time)
    nxt = st.groupby("trip_id").shift(-1)
    hop = st.assign(to_=nxt.stop_id, arr_next=nxt.arr).dropna(subset=["to_"])
    k = feed.key
    conn = pd.DataFrame({"trip": k + ":" + hop.trip_id, "frm": k + ":" + hop.stop_id, "to_": k + ":" + hop.to_,
                         "dep": hop.dep, "arr": hop.arr_next.astype(int)})
    stops = _read(z, "stops.txt")
    stops = stops[stops.stop_id.isin(set(st.stop_id))]
    stops = pd.DataFrame({"id": k + ":" + stops.stop_id, "name": stops.stop_name, "lat": stops.stop_lat.astype(float),
                          "lon": stops.stop_lon.astype(float), "mode": feed.mode})
    trips = pd.DataFrame({"id": k + ":" + trips.trip_id, "label": trips.label, "mode": feed.mode,
                          "nyc": trips.nyc.astype(int)})
    return stops, trips, conn


def build(db_path=PATHS.db, date=RULES.service_date, feeds=FEEDS, roads: Roads | None = None):
    db = sqlite3.connect(db_path); db.executescript(SCHEMA)
    for f in feeds:
        stops, trips, conn = load_feed(f, date)
        stops.to_sql("stops", db, if_exists="append", index=False)
        trips.to_sql("trips", db, if_exists="append", index=False)
        conn.to_sql("conn", db, if_exists="append", index=False)
        print(f"{f.key}: {len(stops)} stops, {len(trips)} trips, {len(conn)} hops")
    ids, lat, lon = zip(*db.execute("select id, lat, lon from stops"))
    pairs = (roads or Roads()).walk_pairs(lat, lon, RULES.max_transfer_walk_s)
    db.executemany("insert into xfer values(?,?,?)", [(ids[i], ids[j], s) for i, j, s in pairs])
    db.executescript("create index ix_conn on conn(dep); create index ix_xfer on xfer(frm);")
    db.commit()
    print(f"{len(pairs)} walking transfers")
