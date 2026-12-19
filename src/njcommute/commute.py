"""Composition root: wires roads, timetable, parking and endpoints into morning/evening commutes.

    svc = CommuteService.load()
    svc.morning(home, office, departures)      # home -> office
    svc.evening(home, office, departures, car_at=stop_index)   # office -> home
"""
from __future__ import annotations
from dataclasses import dataclass
from functools import cached_property
from .config import PATHS, RULES, RoutingRules
from .network.roads import Roads
from .network.towns import TownLocator
from .routing.endpoints import DriveAndPark, Fastest, Walk
from .routing.planner import Journey, Planner
from .routing.timetable import Timetable
from .transit.parking import ParkingRules


@dataclass
class CommuteService:
    tt: Timetable
    roads: Roads
    towns: TownLocator
    parking: ParkingRules
    rules: RoutingRules = RULES

    @classmethod
    def load(cls, db_path=PATHS.db, parking_policy: str = RULES.parking_policy) -> "CommuteService":
        tt = Timetable(db_path)
        return cls(tt, Roads(), TownLocator(), ParkingRules(tt.db, parking_policy))

    @cached_property
    def planner(self): return Planner(self.tt)

    @cached_property
    def _walk_home(self): return Walk(self.tt, self.roads, self.rules.max_walk_access_s)

    @cached_property
    def _walk_office(self): return Walk(self.tt, self.roads, self.rules.max_walk_egress_s)

    @cached_property
    def _drive(self): return DriveAndPark(self.tt, self.roads, self.parking, self.towns, self.rules.max_drive_s)

    def _home_side(self, car: bool, car_at: int | None = None):
        if not car: return self._walk_home
        drive = self._drive if car_at is None else self._drive.restricted_to([car_at])
        return Fastest(self._walk_home, drive)

    def morning(self, home, office, departures, car: bool = True) -> list[Journey]:
        return self.planner.sweep(home, office, self._home_side(car), self._walk_office, departures)

    def evening(self, home, office, departures, car: bool = True, car_at: int | None = None) -> list[Journey]:
        """car_at: stop index where the car was left in the morning (None = any station)."""
        return self.planner.sweep(office, home, self._walk_office, self._home_side(car, car_at), departures)

    def parked_at(self, j: Journey) -> int | None:
        return j.first_stop if j.first[0].startswith("drive") else None
