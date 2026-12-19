"""All tunable settings in one place. Values marked ESTIMATE are assumptions, not measured data."""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Feed:
    """A GTFS feed: `key` prefixes its stop/trip ids, `mode` drives access rules."""
    key: str
    mode: str                     # rail | bus | subway
    zip_name: str
    url: str
    route_filter: frozenset[str] | None = None   # route_short_name allow-list (None = all)


# NJT bus routes that run into Manhattan (flagged trips.nyc = 1; all other buses are feeders).
NYC_BUS_ROUTES = frozenset(
    "101 102 105 107 108 109 111 112 113 114 115 116 117 119 120 121 122 123 124 125 126 127 128 129 "
    "130 131 132 133 135 136 137 138 139 144 145 148 151 153 154 155 156 157 158 159 160 161 162 163 "
    "164 165 166 167 168 171 175 177 178 181 182 186 188 190 191 192 193 194 195 196 197 198 199 319 "
    "320 321 324 355".split())

FEEDS = (
    Feed("rail", "rail", "njt_rail.zip", "https://storage.googleapis.com/mobilitydata-datasets-prod/mdb-509/latest.zip"),
    Feed("bus", "bus", "njt_bus.zip", "https://storage.googleapis.com/mobilitydata-datasets-prod/mdb-508/latest.zip"),
    Feed("subway", "subway", "mta_subway.zip", "https://rrgtfsfeeds.s3.amazonaws.com/gtfs_subway.zip"),
)


@dataclass(frozen=True)
class Paths:
    data: Path = ROOT / "data"
    gtfs: Path = ROOT / "data" / "gtfs"
    reference: Path = ROOT / "data" / "reference"
    build: Path = ROOT / "data" / "build"          # generated, git-ignored
    db: Path = ROOT / "data" / "build" / "commute.db"
    roads: Path = ROOT / "data" / "build" / "roads.parquet"
    graph: Path = ROOT / "data" / "build" / "roads_graph.npz"
    towns: Path = ROOT / "data" / "build" / "towns.parquet"
    addresses: Path = ROOT / "data" / "build" / "addresses.parquet"
    parking_csv: Path = ROOT / "data" / "reference" / "station_parking.csv"
    homes_csv: Path = ROOT / "data" / "homes.csv"   # personal, git-ignored


@dataclass(frozen=True)
class Region:
    """Bounding box for downloads: New Jersey plus Manhattan."""
    xmin: float = -75.60
    xmax: float = -73.88
    ymin: float = 38.90
    ymax: float = 41.36
    overture_release: str = "2026-12-16.0"


@dataclass(frozen=True)
class RoadSpeeds:
    # class -> (default mph, factor applied to a posted limit for signals/merges). ESTIMATE.
    by_class: dict = field(default_factory=lambda: {
        "motorway": (60, .90), "trunk": (45, .80), "primary": (32, .75), "secondary": (28, .75),
        "tertiary": (25, .75), "unclassified": (22, .75), "residential": (20, .75),
        "living_street": (10, .7), "service": (10, .7), "unknown": (18, .75)})
    # Rush-hour slowdown vs free flow, by class. ESTIMATE: no traffic data is used.
    peak: dict = field(default_factory=lambda: {
        "motorway": 1.6, "trunk": 1.5, "primary": 1.35, "secondary": 1.3, "tertiary": 1.2})
    peak_other: float = 1.1
    no_walk: frozenset = frozenset({"motorway"})
    no_drive: frozenset = frozenset({"footway", "path", "steps", "cycleway", "pedestrian", "bridleway", "track"})
    walk_mph: float = 3.0


@dataclass(frozen=True)
class RoutingRules:
    service_date: str = "20261216"      # a normal Wednesday covered by all feeds
    max_walk_access_s: int = 25 * 60    # home -> stop
    max_walk_egress_s: int = 35 * 60    # stop -> office (Penn -> Midtown can be ~30 min)
    max_drive_s: int = 35 * 60
    park_s: int = 6 * 60                # ESTIMATE: park when the station has no parking row
    to_platform_s: int = 3 * 60         # ESTIMATE: car -> platform
    min_transfer_s: int = 60
    max_transfer_walk_s: int = 360
    horizon_s: int = 4 * 3600
    short_hop_m: float = 250            # straight-line x1.3 for very short walks (snapping noise)
    parking_policy: str = "open"        # open: unknown stations allowed but flagged | known: verified only


PATHS = Paths()
REGION = Region()
SPEEDS = RoadSpeeds()
RULES = RoutingRules()
NY_PENN = (40.750046, -73.992358)
