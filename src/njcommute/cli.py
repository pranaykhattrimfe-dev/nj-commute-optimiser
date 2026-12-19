"""Command line:  python -m njcommute <command> ...

  fetch [roads|towns|addresses|all]    download Overture data into data/build/
  build [roads|transit|parking|all]    build the road graph and commute.db
  route FROM TO [--pm]                 sweep departures for one trip (addresses or "lat,lon")
  sweep-towns [--only NAME]            all NJ towns -> commute.db (commute_summary view)
  sweep-homes                          data/homes.csv -> commute.db
  summary [--kind town] [--top 25]     print the commute_summary view
"""
from __future__ import annotations
import argparse, re, sqlite3, sys
from .config import NY_PENN, PATHS, RULES
from .geo import hms, parse_hm


def _point(text: str) -> tuple[float, float]:
    """'lat,lon' | 'penn' | '47 Eastbrook Ter, 07039' | '1345 6th Ave' (ZIP optional)."""
    if text.lower() in ("penn", "ny penn"): return NY_PENN
    m = re.fullmatch(r"\s*(-?\d+\.\d+)\s*,\s*(-?\d+\.\d+)\s*", text)
    if m: return float(m.group(1)), float(m.group(2))
    from .sources.geocode import Geocoder
    z = re.search(r"\b(\d{5})\s*$", text)
    addr = re.sub(r",?\s*\d{5}\s*$", "", text).split(",")[0]
    ll = Geocoder().lookup([(addr, z.group(1) if z else None)])[0]
    if ll is None: sys.exit(f"could not geocode {text!r} (add the ZIP, or pass lat,lon)")
    return ll


def cmd_fetch(a):
    from .sources import overture
    PATHS.build.mkdir(parents=True, exist_ok=True)
    for what in (["roads", "towns", "addresses"] if a.what == "all" else [a.what]):
        print(what, getattr(overture, f"fetch_{what}")())


def cmd_build(a):
    PATHS.build.mkdir(parents=True, exist_ok=True)
    steps = ["roads", "transit", "parking"] if a.what == "all" else [a.what]
    if "roads" in steps:
        from .network.roads import build_graph; print("road graph", build_graph())
    if "transit" in steps:
        from .transit.gtfs import build; build()
    if "parking" in steps:
        from .transit.parking import build; print(build(), "stops with parking data")


def cmd_route(a):
    from .commute import CommuteService
    home, office = _point(a.frm), _point(a.to)
    svc = CommuteService.load(parking_policy=a.parking)
    t0 = parse_hm(a.start or ("17:00" if a.pm else "6:00")); t1 = parse_hm(a.end or ("19:30" if a.pm else "9:30"))
    times = range(t0, t1 + 1, a.step * 60)
    # 'route A B --pm' means the evening trip B -> A (A is home)
    js = svc.evening(home, office, times, car=not a.no_car) if a.pm else svc.morning(home, office, times, car=not a.no_car)
    print("leave  arrive  minutes  route")
    for j in js: print(f"{hms(j.leave)}  {hms(j.arrive)}  {j.minutes:5.0f}    {j.describe()}")
    if js:
        b = min(js, key=lambda j: j.minutes)
        print(f"\nfastest: leave {hms(b.leave)}, arrive {hms(b.arrive)} ({b.minutes:.0f} min)")


def cmd_sweep(a, kind):
    from .analysis import places, sweep
    office = _point(a.to)
    if kind == "town": ps = places.towns(a.only)
    else:
        ps, missing = places.homes()
        for m in missing: print("NOT GEOCODED:", m)
    sweep.run(ps, office=office, window=sweep.SweepWindow(step_min=a.step), policy=a.parking, procs=a.procs)
    cmd_summary(argparse.Namespace(kind=kind, top=a.top))


def cmd_summary(a):
    db = sqlite3.connect(PATHS.db)
    cur = db.execute("select name, am_min, am_leave, am_arrive, am_access, am_station, am_transfers, am_backup_wait_min,"
                     " pm_min, pm_home, daily_min from commute_summary where kind=? order by daily_min limit ?", (a.kind, a.top))
    print(" | ".join(c[0] for c in cur.description))
    for r in cur: print(" | ".join("" if v is None else str(v) for v in r))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="njcommute", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch"); f.add_argument("what", nargs="?", default="all", choices=["roads", "towns", "addresses", "all"])
    b = sub.add_parser("build"); b.add_argument("what", nargs="?", default="all", choices=["roads", "transit", "parking", "all"])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--parking", choices=["open", "known"], default=RULES.parking_policy,
                        help="open: stations without parking data allowed (flagged); known: verified only")
    common.add_argument("--step", type=int, default=5, help="minutes between departures")
    r = sub.add_parser("route", parents=[common]); r.add_argument("frm", metavar="FROM"); r.add_argument("to", metavar="TO")
    r.add_argument("--pm", action="store_true", help="evening: TO -> FROM"); r.add_argument("--no-car", action="store_true")
    r.add_argument("--start", help="first departure, e.g. 6:30"); r.add_argument("--end", help="last departure")
    for k in ("towns", "homes"):
        s = sub.add_parser(f"sweep-{k}", parents=[common]); s.add_argument("--to", default="penn", help="office")
        s.add_argument("--procs", type=int, default=3); s.add_argument("--top", type=int, default=25)
        if k == "towns": s.add_argument("--only")
        else: s.set_defaults(only=None)
    sm = sub.add_parser("summary"); sm.add_argument("--kind", default="town"); sm.add_argument("--top", type=int, default=25)
    a = ap.parse_args(argv)
    {"fetch": cmd_fetch, "build": cmd_build, "route": cmd_route, "summary": cmd_summary,
     "sweep-towns": lambda a: cmd_sweep(a, "town"), "sweep-homes": lambda a: cmd_sweep(a, "home")}[a.cmd](a)


if __name__ == "__main__":
    main()
