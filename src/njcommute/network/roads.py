"""Road network: build drive/walk graphs from Overture road segments, and query travel times.

Drive edge weights are rush-hour ESTIMATES (posted limit or class default, x per-class peak
factor from config.RoadSpeeds). No live or historical traffic.
"""
from __future__ import annotations
import numpy as np, pyarrow.parquet as pq, shapely
from scipy import sparse
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree
from ..config import PATHS, SPEEDS, RoadSpeeds
from ..geo import project, MPH_TO_MPS

MOTOR_MODES = {"motor_vehicle", "car", "vehicle"}


def _restrictions(rows):
    """-> (oneway: +1 forward only / -1 backward only / 0, no_car flag) per segment."""
    oneway = np.zeros(len(rows), np.int8); nocar = np.zeros(len(rows), bool)
    for i, ar in enumerate(rows):
        for r in ar or ():
            w = r.get("when") or {}
            modes = set(w.get("mode") or [])
            if (r["access_type"] != "denied" or (modes and not modes & MOTOR_MODES) or r.get("between")
                    or any(w.get(k) for k in ("during", "using", "recognized", "vehicle"))):
                continue
            h = w.get("heading")
            if h == "backward": oneway[i] = 1
            elif h == "forward": oneway[i] = -1
            elif modes: nocar[i] = True
    return oneway, nocar


def _speeds_mph(classes, limits, sp: RoadSpeeds):
    mph = np.array([sp.by_class.get(c, (18, .75))[0] for c in classes], float)
    for i, sl in enumerate(limits):
        for s in sl or ():
            ms = s.get("max_speed")
            if ms and ms.get("value") and not s.get("when") and not s.get("between"):
                v = ms["value"] * (0.621371 if ms.get("unit") == "km/h" else 1)
                mph[i] = v * sp.by_class.get(classes[i], (18, .75))[1]
                break
    return mph


def _min_coo(r, c, w, n):
    """Edge list -> COO matrix, keeping the cheapest of parallel edges."""
    o = np.lexsort((w, c, r)); r, c, w = r[o], c[o], w[o]
    first = np.r_[True, (r[1:] != r[:-1]) | (c[1:] != c[:-1])]
    return sparse.coo_matrix((w[first], (r[first], c[first])), shape=(n, n))


def _main_component(M):
    _, lab = connected_components(M, directed=True, connection="strong")
    return lab == np.bincount(lab).argmax()


def build_graph(src=PATHS.roads, out=PATHS.graph, sp: RoadSpeeds = SPEEDS):
    t = pq.read_table(src, columns=["class", "connectors", "speed_limits", "access_restrictions", "geometry"])
    cls = np.array(t.column("class").fill_null("unknown").to_pylist(), dtype=object)
    geom = shapely.from_wkb(t.column("geometry").to_numpy(zero_copy_only=False))
    seg_len = shapely.length(shapely.transform(geom, lambda c: project(c[:, 0], c[:, 1])))
    oneway, nocar = _restrictions(t.column("access_restrictions").to_pylist())
    mph = _speeds_mph(cls, t.column("speed_limits").to_pylist(), sp)
    peak = np.array([sp.peak.get(c, sp.peak_other) for c in cls])

    # split every segment at its connectors -> edges between consecutive connectors
    conn = t.column("connectors").combine_chunks(); flat = conn.flatten()
    cid = flat.field("connector_id").to_numpy(zero_copy_only=False); at = flat.field("at").to_numpy()
    seg = np.repeat(np.arange(len(cls)), np.diff(conn.offsets.to_numpy()))
    uniq, node = np.unique(cid, return_inverse=True); n = len(uniq)
    xy = shapely.get_coordinates(shapely.line_interpolate_point(geom[seg], at, normalized=True))
    lon = np.zeros(n); lat = np.zeros(n); lon[node] = xy[:, 0]; lat[node] = xy[:, 1]
    same = seg[1:] == seg[:-1]
    a, b, s = node[:-1][same], node[1:][same], seg[:-1][same]
    L = (at[1:] - at[:-1])[same] * seg_len[s]
    keep = a != b; a, b, s, L = a[keep], b[keep], s[keep], L[keep]

    drive = np.array([c not in sp.no_drive for c in cls])[s] & ~nocar[s]
    dsec = L / (mph[s] * MPH_TO_MPS) * peak[s]
    fw, bw = drive & (oneway[s] >= 0), drive & (oneway[s] <= 0)
    D = _min_coo(np.r_[a[fw], b[bw]], np.r_[b[fw], a[bw]], np.r_[dsec[fw], dsec[bw]], n)
    walk = np.array([c not in sp.no_walk for c in cls])[s]
    wsec = L / (sp.walk_mph * MPH_TO_MPS)
    W = _min_coo(np.r_[a[walk], b[walk]], np.r_[b[walk], a[walk]], np.r_[wsec[walk], wsec[walk]], n)

    # snap targets: local streets (not highways) in the main connected component
    local = np.array([c not in sp.no_drive and c not in ("motorway", "trunk") for c in cls])[s] & ~nocar[s]
    d_snap = np.zeros(n, bool); d_snap[np.r_[a[local], b[local]]] = True; d_snap &= _main_component(D.tocsr())
    w_snap = np.zeros(n, bool); w_snap[np.r_[a[walk], b[walk]]] = True; w_snap &= _main_component(W.tocsr())
    np.savez_compressed(out, lat=lat, lon=lon, d_row=D.row, d_col=D.col, d_w=D.data.astype(np.float32),
                        w_row=W.row, w_col=W.col, w_w=W.data.astype(np.float32), d_snap=d_snap, w_snap=w_snap)
    return n, D.nnz, W.nnz


class Roads:
    """Walk and drive times on the road graph. Points are snapped to the nearest usable node;
    the snap distance is added at walking speed."""

    def __init__(self, path=PATHS.graph, walk_mph: float = SPEEDS.walk_mph):
        z = np.load(path); n = len(z["lat"])
        self.walk_mps = walk_mph * MPH_TO_MPS
        self.D = sparse.csr_matrix((z["d_w"], (z["d_row"], z["d_col"])), shape=(n, n))
        self.DT = self.D.T.tocsr()
        self.W = sparse.csr_matrix((z["w_w"], (z["w_row"], z["w_col"])), shape=(n, n))
        xy = project(z["lon"], z["lat"])
        self._snap = {m: (ids, cKDTree(xy[ids])) for m, ids in
                      (("drive", np.flatnonzero(z["d_snap"])), ("walk", np.flatnonzero(z["w_snap"])))}

    def snap(self, lat, lon, mode):
        ids, tree = self._snap[mode]
        d, i = tree.query(project(np.atleast_1d(lon), np.atleast_1d(lat)))
        return ids[i], d

    def times_from(self, lat, lon, mode, limit_s, reverse=False):
        """Seconds from (lat, lon) to every node (drive + reverse: from every node to the point)."""
        node, d = self.snap(lat, lon, mode)
        if mode == "drive":
            t = dijkstra(self.DT if reverse else self.D, indices=int(node[0]), limit=limit_s)
        else:
            t = dijkstra(self.W, directed=False, indices=int(node[0]), limit=limit_s)
        return t + d[0] / self.walk_mps

    def at_points(self, node_times, lat, lon, mode):
        node, d = self.snap(lat, lon, mode)
        return node_times[node] + d / self.walk_mps

    def walk_pairs(self, lat, lon, max_s, chunk=32):
        """(i, j, seconds) for all point pairs within max_s of network walking."""
        lat, lon = np.asarray(lat), np.asarray(lon)
        node, d = self.snap(lat, lon, "walk"); off = d / self.walk_mps
        cand = cKDTree(project(lon, lat)).query_pairs(max_s * self.walk_mps, output_type="ndarray")
        cand = np.r_[cand, cand[:, ::-1]]
        src = np.unique(node[cand[:, 0]]); out = []
        for k in range(0, len(src), chunk):
            S = src[k:k + chunk]; T = dijkstra(self.W, directed=False, indices=S, limit=max_s)
            row = {v: r for r, v in enumerate(S)}
            c = cand[np.isin(node[cand[:, 0]], S)]
            s = T[[row[v] for v in node[c[:, 0]]], node[c[:, 1]]] + off[c[:, 0]] + off[c[:, 1]]
            ok = s <= max_s
            out += list(zip(c[ok, 0].tolist(), c[ok, 1].tolist(), s[ok].tolist()))
        return out
