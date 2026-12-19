"""How you get between a point (home or office) and transit stops.

Each Endpoint returns, per stop, the seconds needed and a short description. Add a new way of
reaching stations (bike, kiss-and-ride, ride-hail, traffic API) by adding a class here; the
planner doesn't change.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
import numpy as np
from ..config import RULES
from ..geo import metres
from ..network.roads import Roads
from ..network.towns import TownLocator
from ..transit.parking import ParkingRules
from .timetable import Timetable


@dataclass
class StopTimes:
    seconds: np.ndarray     # per stop; inf = not usable
    how: list[str]          # per stop description, e.g. "walk" or "drive+park [daily $4]"


class Endpoint(ABC):
    @abstractmethod
    def times(self, lat: float, lon: float, toward_point: bool) -> StopTimes:
        """toward_point=False: point -> stops (leaving home).  True: stops -> point (going home)."""


class Walk(Endpoint):
    def __init__(self, tt: Timetable, roads: Roads, max_s: int):
        self.tt, self.roads, self.max_s = tt, roads, max_s

    def times(self, lat, lon, toward_point=False):
        t = self.roads.at_points(self.roads.times_from(lat, lon, "walk", self.max_s), self.tt.lat, self.tt.lon, "walk")
        m = metres(lat, lon, self.tt.lat, self.tt.lon)       # very short hops: skip snapping noise
        short = m < RULES.short_hop_m
        t = np.where(short, np.minimum(t, m * 1.3 / self.roads.walk_mps), t)
        t = np.where(t <= self.max_s, t, np.inf)
        return StopTimes(t, ["walk"] * len(t))


class DriveAndPark(Endpoint):
    """Drive between the point and an NJ rail station, park (rules per home town), walk to platform."""

    def __init__(self, tt: Timetable, roads: Roads, parking: ParkingRules, towns: TownLocator,
                 max_s: int = RULES.max_drive_s, only_stops: list[int] | None = None):
        self.tt, self.roads, self.parking, self.towns, self.max_s = tt, roads, parking, towns, max_s
        self.only_stops = only_stops
        self._stations = np.array([i for i in np.flatnonzero(tt.mode == "rail")
                                   if towns.town(tt.lat[i], tt.lon[i]) is not None])   # no parking in NYC

    def restricted_to(self, stops: list[int]) -> "DriveAndPark":
        return DriveAndPark(self.tt, self.roads, self.parking, self.towns, self.max_s, stops)

    def times(self, lat, lon, toward_point=False):
        st = self._stations if self.only_stops is None else np.asarray(self.only_stops)
        nt = self.roads.times_from(lat, lon, "drive", self.max_s, reverse=toward_point)
        drive = self.roads.at_points(nt, self.tt.lat[st], self.tt.lon[st], "drive")
        town = self.towns.town(lat, lon)
        sec = np.full(len(self.tt), np.inf); how = [""] * len(self.tt)
        verb = "walk to car+drive" if toward_point else "drive+park"
        for i, d in zip(st, drive):
            if d > self.max_s: continue
            p = self.parking.option(self.tt.stop_id[i], town)
            sec[i] = d + p.seconds + RULES.to_platform_s
            how[i] = verb + (f" [{p.note}]" if p.note else "")
        return StopTimes(sec, how)


class Fastest(Endpoint):
    """Per stop, the quickest of several endpoints."""

    def __init__(self, *parts: Endpoint):
        self.parts = parts

    def times(self, lat, lon, toward_point=False):
        res = [p.times(lat, lon, toward_point) for p in self.parts]
        sec = np.vstack([r.seconds for r in res]); k = sec.argmin(axis=0)
        return StopTimes(sec[k, np.arange(sec.shape[1])], [res[j].how[i] for i, j in enumerate(k)])
