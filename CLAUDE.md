# nj-commute-optimiser

Goal: choose an NJ home by door-to-door commute to a Midtown office (pass it with --to),
mixing car + walk + NJ Transit + subway; later rank homes by commute + public schools.

## User preferences
- Brief, precise answers. Flag assumptions; say when a number is an estimate.
- Commutes: arrive about 9:00 AM, leave about 6:00 PM. Owns a car (drives to stations).

## Working rules
- Every tunable value lives in `src/njcommute/config.py`; don't hard-code numbers elsewhere.
- New access modes: subclass `routing.endpoints.Endpoint`; wire it in `commute.py` only.
- Generated data goes in `data/build/` (git-ignored). `data/homes.csv` is personal (git-ignored).
- Station parking facts: add rows to `data/reference/station_parking.csv` with source URL and date.
- Use uv: `uv sync`, `uv run ...`. Run `uv run pytest` after changes.

## Open work
1. Schools: NJ School Performance Reports (nj.gov/education/spr) -> tables + ranking.
2. Validate routes against NJ Transit's trip planner.
3. Traffic-aware drive times (e.g. Google Routes API) as an Endpoint.
4. PATH / NY Waterway / private bus feeds; parking for more stations.
