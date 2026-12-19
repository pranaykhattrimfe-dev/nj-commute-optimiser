"""Timetable arrays loaded once from commute.db for the scan."""
from __future__ import annotations
import sqlite3
import numpy as np
from ..config import PATHS


class Timetable:
    def __init__(self, db_path=PATHS.db):
        self.db = db = sqlite3.connect(db_path, check_same_thread=False)
        rows = db.execute("select id, name, lat, lon, mode from stops").fetchall()
        self.stop_id = [r[0] for r in rows]; self.index = {s: i for i, s in enumerate(self.stop_id)}
        self.name = [r[1] for r in rows]
        self.lat = np.array([r[2] for r in rows]); self.lon = np.array([r[3] for r in rows])
        self.mode = np.array([r[4] for r in rows])
        trips = db.execute("select id, label from trips").fetchall()
        tix = {t: i for i, (t, _) in enumerate(trips)}; self.trip_label = [l for _, l in trips]
        c = db.execute("select trip, frm, to_, dep, arr from conn order by dep").fetchall()
        self.c_trip = np.array([tix[x[0]] for x in c], np.int64)
        self.c_frm = np.array([self.index[x[1]] for x in c], np.int64)
        self.c_to = np.array([self.index[x[2]] for x in c], np.int64)
        self.c_dep = np.array([x[3] for x in c], np.int64)
        self.c_arr = np.array([x[4] for x in c], np.int64)
        fp = db.execute("select frm, to_, sec from xfer").fetchall()
        f = np.array([self.index[x[0]] for x in fp], np.int64); o = np.argsort(f, kind="stable")
        self.fp_to = np.array([self.index[fp[i][1]] for i in o], np.int64)
        self.fp_s = np.array([round(fp[i][2]) for i in o], np.int64)
        self.fp_ptr = np.searchsorted(f[o], np.arange(len(rows) + 1)).astype(np.int64)

    def __len__(self):
        return len(self.stop_id)
