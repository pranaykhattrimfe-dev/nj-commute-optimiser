"""Morning/evening departure sweeps for places (towns or homes), stored in SQLite.

One table for every kind of place (DRY): place(kind, place_id, ...), place_trip(kind, place_id, ...),
and one view commute_summary with the arrive-by-9 / leave-at-6 numbers.
"""
from __future__ import annotations
import json, sqlite3, time
from dataclasses import dataclass
from multiprocessing import Pool
from typing import Iterable
from ..commute import CommuteService
from ..config import PATHS, NY_PENN
from ..geo import hms, parse_hm
from ..routing.planner import Journey


@dataclass(frozen=True)
class SweepWindow:
    am_from: str = "6:00"; am_to: str = "9:30"; am_arrive_by: str = "9:00"
    pm_from: str = "17:00"; pm_to: str = "19:30"; pm_leave_at: str = "18:00"
    step_min: int = 5

    def am_times(self): return range(parse_hm(self.am_from), parse_hm(self.am_to) + 1, self.step_min * 60)
    def pm_times(self): return range(parse_hm(self.pm_from), parse_hm(self.pm_to) + 1, self.step_min * 60)


@dataclass(frozen=True)
class Place:
    kind: str           # town | home
    place_id: int
    name: str
    lat: float
    lon: float
    extra: dict


SCHEMA = """
create table if not exists place(kind text, place_id int, name text, lat real, lon real, extra text,
  primary key(kind, place_id));
create table if not exists place_trip(kind text, place_id int, period text, leave int, arrive int, minutes real,
  first_how text, first_stop text, last_how text, last_stop text, transfers int, legs text);
create index if not exists ix_place_trip on place_trip(kind, place_id, period);
create table if not exists sweep_meta(kind text, k text, v text, primary key(kind, k));
"""

SUMMARY = """
drop view if exists commute_summary;
create view commute_summary as
with am as (select * from place_trip where period='am'), pm as (select * from place_trip where period='pm'),
am9 as (select * from (select a.*, row_number() over (partition by kind, place_id order by leave desc, minutes) rn
                       from am a where arrive <= {by}) where rn=1),
pm6 as (select * from (select p.*, row_number() over (partition by kind, place_id order by arrive, leave desc) rn
                       from pm p where leave >= {at}) where rn=1)
select p.kind, p.place_id, p.name, p.extra,
  am9.minutes am_min, printf('%02d:%02d', am9.leave/3600, am9.leave%3600/60) am_leave,
  printf('%02d:%02d', am9.arrive/3600, am9.arrive%3600/60) am_arrive,
  am9.first_how am_access, am9.first_stop am_station, am9.transfers am_transfers,
  round(((select min(a.arrive) from am a where a.kind=p.kind and a.place_id=p.place_id and a.arrive > am9.arrive) - am9.arrive)/60.0, 1)
     am_backup_wait_min,
  (select count(*) from am a where a.kind=p.kind and a.place_id=p.place_id and a.arrive between {by}-3600 and {by}) am_options_last_hour,
  pm6.minutes pm_min, printf('%02d:%02d', pm6.leave/3600, pm6.leave%3600/60) pm_leave,
  printf('%02d:%02d', pm6.arrive/3600, pm6.arrive%3600/60) pm_home, pm6.transfers pm_transfers,
  round(((select min(q.leave) from pm q where q.kind=p.kind and q.place_id=p.place_id and q.leave > pm6.leave) - pm6.leave)/60.0, 1)
     pm_backup_wait_min,
  round(coalesce(am9.minutes, 999) + coalesce(pm6.minutes, 999), 1) daily_min
from place p left join am9 on am9.kind=p.kind and am9.place_id=p.place_id
             left join pm6 on pm6.kind=p.kind and pm6.place_id=p.place_id;
"""


def journey_row(place: Place, period: str, j: Journey):
    return (place.kind, place.place_id, period, j.leave, j.arrive, round(j.minutes, 1), j.first[0], j.first[1],
            j.last[0], j.last[1], j.transfers,
            json.dumps([[l.route, l.board, l.alight, hms(l.dep), hms(l.arr)] for l in j.legs]))


def commute_for(svc: CommuteService, place: Place, office, w: SweepWindow):
    """AM sweep; then PM with the car where the arrive-by-9 trip left it."""
    am = svc.morning((place.lat, place.lon), office, w.am_times())
    by = [j for j in am if j.arrive <= parse_hm(w.am_arrive_by)]
    pick = max(by, key=lambda j: (j.leave, -j.minutes)) if by else None
    car_at = svc.parked_at(pick) if pick else None
    pm = svc.evening((place.lat, place.lon), office, w.pm_times(), car=pick is None or car_at is not None, car_at=car_at)
    return [journey_row(place, "am", j) for j in am] + [journey_row(place, "pm", j) for j in pm]


_svc = None; _ctx = None
def _init(policy, office, window):
    global _svc, _ctx
    _svc = CommuteService.load(parking_policy=policy); _ctx = (office, window)

def _one(place):
    return commute_for(_svc, place, *_ctx)


def run(places: list[Place], office=NY_PENN, window=SweepWindow(), policy="open", procs=3, db_path=PATHS.db):
    db = sqlite3.connect(db_path); db.executescript(SCHEMA)
    kinds = {p.kind for p in places}
    for k in kinds:
        db.execute("delete from place_trip where kind=?", (k,)); db.execute("delete from place where kind=?", (k,))
        db.executemany("insert or replace into sweep_meta values(?,?,?)", [(k, "office", f"{office[0]},{office[1]}"),
            (k, "window", json.dumps(window.__dict__)), (k, "parking_policy", policy), (k, "run_at", time.strftime("%Y-%m-%d %H:%M"))])
    db.executemany("insert into place values(?,?,?,?,?,?)",
                   [(p.kind, p.place_id, p.name, p.lat, p.lon, json.dumps(p.extra, default=str)) for p in places])
    db.commit(); t0 = time.time()
    with Pool(procs, initializer=_init, initargs=(policy, office, window)) as pool:
        for n, rows in enumerate(pool.imap_unordered(_one, places), 1):
            db.executemany("insert into place_trip values(?,?,?,?,?,?,?,?,?,?,?,?)", rows)
            if n % 25 == 0: db.commit(); print(f"{n}/{len(places)} {time.time() - t0:.0f}s", flush=True)
    db.executescript(SUMMARY.format(by=parse_hm(window.am_arrive_by), at=parse_hm(window.pm_leave_at)))
    db.commit()
