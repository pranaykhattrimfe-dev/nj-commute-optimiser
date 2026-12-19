# nj-commute-optimiser

Door-to-door commute planner for choosing a home in New Jersey with a job in Midtown Manhattan.
One trip can mix **driving to a station and parking, walking, NJ Transit rail / light rail / bus,
and the NYC subway**, and the tool sweeps departure times to find the best one.

## Quick start

```bash
uv sync                                   # Python 3.12 env from uv.lock (includes pytest)
uv run python -m njcommute fetch          # Overture Maps roads, NJ towns, address points -> data/build/ (~700 MB)
uv run python -m njcommute build          # road graph, commute.db (GTFS from data/gtfs/), station parking
uv run python -m njcommute route "47 Eastbrook Ter, 07039" "1345 6th Ave"        # morning sweep 6:00-9:30
uv run python -m njcommute route "47 Eastbrook Ter, 07039" "1345 6th Ave" --pm   # evening, office -> home
uv run python -m njcommute sweep-towns --to "1345 6th Ave"   # every NJ municipality -> commute_summary view
cp data/homes.example.csv data/homes.csv && uv run python -m njcommute sweep-homes --to "1345 6th Ave"
uv run pytest
```

Places are an address (ZIP optional), `lat,lon`, or `penn`. Use `--parking known` to allow only
stations with verified parking, `--no-car` for walk + transit only, `--step` for sweep spacing.

## Layout

```
src/njcommute/
  config.py            every tunable number and path (speeds, limits, feeds, service date)
  geo.py               projection / distance / time helpers
  sources/overture.py  downloads (roads, municipalities, address points)
  sources/geocode.py   offline address -> lat/lon
  network/roads.py     build drive + walk graphs; Roads: travel times on them
  network/towns.py     point -> NJ municipality
  transit/gtfs.py      GTFS zips -> commute.db (stops, trips, conn, xfer)
  transit/parking.py   station parking table + rules by home town
  routing/csa.py       connection scan (numba), pure arrays
  routing/timetable.py commute.db -> arrays
  routing/endpoints.py Walk, DriveAndPark, Fastest: how you reach stops from a point
  routing/planner.py   Journey / Leg, sweeps
  commute.py           CommuteService: wires everything (the one composition root)
  analysis/            sweeps for towns and homes, SQLite summary view
  cli.py               command line
data/gtfs/             NJ Transit rail + bus, MTA subway GTFS zips (committed)
data/reference/        station_parking.csv (one row per lot, with source URL), the xlsx workbook
scripts/xlsx/          scripts that built the workbook tabs
```

To add a way of reaching stations (bike, ride-hail, a traffic API for drive times), add an
`Endpoint` subclass in `routing/endpoints.py` and use it in `commute.py`; nothing else changes.
New data sources go in `sources/`, new reports in `analysis/`.

## Data and what is an estimate

| Input | Source | Notes |
|---|---|---|
| NJ Transit rail, bus | GTFS via Mobility Database (mdb-509 rail 2026-12-03, mdb-508 bus 2026-12-08) | schedules for Wed 2026-12-16 |
| NYC subway | MTA GTFS (fall 2026 pick) | |
| Roads, walking paths | Overture Maps 2026-12-16 (OpenStreetMap) | |
| Drive speeds | posted limit or class default x signal factor x rush-hour factor | **ESTIMATE**, no traffic data |
| Parking time | 6 min (8 at garages) + 3 min to platform | **ESTIMATE** |
| Station parking rules | NJ TRANSIT station pages, 25 stations | others flagged `parking UNVERIFIED` |
| Town origin | one label point per municipality | **ESTIMATE** for big townships; use addresses |

Not modelled yet: PATH, NY Waterway, private buses (e.g. Lakeland, DeCamp), real-time delays,
lots filling up, school quality.

## Database (data/build/commute.db)

`stops, trips, conn, xfer` (transit), `parking_lot, station_parking`, `place, place_trip`
(sweep results for towns and homes), view `commute_summary`: per place, the latest morning
departure that arrives by 9:00 and the first evening trip after 18:00 (with the car at the
morning station), transfers, and the wait for the next option if you miss it.
