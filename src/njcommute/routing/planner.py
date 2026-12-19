"""Door-to-door journeys: endpoint at the start + transit scan + endpoint at the end."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Iterable
import numpy as np
from ..config import RULES
from ..geo import hms
from . import csa
from .endpoints import Endpoint, StopTimes
from .timetable import Timetable


@dataclass
class Leg:
    route: str
    board: str
    alight: str
    dep: int
    arr: int

    def __str__(self):
        return f"{self.route} {self.board} {hms(self.dep)} -> {self.alight} {hms(self.arr)}"


@dataclass
class Journey:
    leave: int                    # leave the start point (just in time for the first vehicle)
    arrive: int
    first: tuple[str, str, float]  # (how, stop, minutes) start point -> first stop
    last: tuple[str, str, float]   # (how, stop, minutes) last stop -> end point
    first_stop: int
    last_stop: int
    legs: list[Leg] = field(default_factory=list)

    @property
    def minutes(self) -> float: return (self.arrive - self.leave) / 60

    @property
    def transfers(self) -> int: return max(len(self.legs) - 1, 0)

    def describe(self) -> str:
        parts = [f"{self.first[0]} to {self.first[1]} ({self.first[2]:.0f} min)"]
        parts += [str(l) for l in self.legs]
        parts.append(f"{self.last[0]} from {self.last[1]} ({self.last[2]:.0f} min)")
        return " | ".join(parts)


class Planner:
    def __init__(self, tt: Timetable):
        self.tt = tt

    def sweep(self, start: tuple[float, float], end: tuple[float, float], start_ep: Endpoint,
              end_ep: Endpoint, departures: Iterable[int]) -> list[Journey]:
        """Earliest arrival for each departure time; duplicate itineraries removed."""
        acc = start_ep.times(*start, toward_point=False)
        egr = end_ep.times(*end, toward_point=True)
        seen: dict = {}
        for t0 in departures:
            j = self.earliest(t0, acc, egr)
            if j: seen.setdefault((j.legs[0].dep if j.legs else t0, j.arrive), j)
        return sorted(seen.values(), key=lambda j: j.leave)

    def earliest(self, t0: int, acc: StopTimes, egr: StopTimes) -> Journey | None:
        tt = self.tt
        T0 = np.where(np.isfinite(acc.seconds), t0 + np.nan_to_num(acc.seconds, posinf=0), csa.INF).astype(np.int64)
        E = np.where(np.isfinite(egr.seconds), np.nan_to_num(egr.seconds, posinf=0), csa.INF).astype(np.int64)
        i0 = int(np.searchsorted(tt.c_dep, t0))
        best, s, T, pb, pa, pw = csa.scan(tt.c_dep, tt.c_arr, tt.c_frm, tt.c_to, tt.c_trip, len(tt.trip_label), T0,
                                         tt.fp_ptr, tt.fp_to, tt.fp_s, E, i0, RULES.min_transfer_s, RULES.horizon_s)
        if s < 0: return None
        end, legs = s, []
        while True:
            if pw[s] >= 0: s = pw[s]; continue
            if pa[s] >= 0:
                b, a = pb[s], pa[s]
                legs.append(Leg(tt.trip_label[tt.c_trip[a]], tt.name[tt.c_frm[b]], tt.name[s], int(tt.c_dep[b]), int(tt.c_arr[a])))
                s = tt.c_frm[b]; continue
            break
        legs.reverse()
        leave = max(int(legs[0].dep - acc.seconds[s]) if legs else t0, t0)
        # describe the last stretch from where you get off (it may include a walk to another stop)
        last_name, last_min = (legs[-1].alight, (best - legs[-1].arr) / 60) if legs else (tt.name[end], egr.seconds[end] / 60)
        return Journey(leave, int(best), (acc.how[s], tt.name[s], acc.seconds[s] / 60),
                       (egr.how[end], last_name, last_min), int(s), int(end), legs)
