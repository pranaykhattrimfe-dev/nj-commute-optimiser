"""Earliest-arrival Connection Scan Algorithm (numba). Pure function of arrays; no I/O."""
import numpy as np
from numba import njit

INF = 2**31 - 1


@njit(cache=True)
def scan(c_dep, c_arr, c_frm, c_to, c_trip, n_trips, T0, fp_ptr, fp_to, fp_s, egress, i0, min_x, horizon):
    """T0[stop]: earliest time at each stop before riding (INF = unreachable).
    egress[stop]: seconds from stop to destination (INF = not an exit).
    Returns (best arrival, exit stop, T, board-connection, alight-connection, walked-from stop).
    A stop labelled by walking keeps the ride (board/alight connections) that preceded the walk."""
    n = T0.shape[0]
    T = T0.copy(); rode = np.zeros(n, np.int8)
    p_board = np.full(n, -1, np.int64); p_alight = np.full(n, -1, np.int64); p_walk = np.full(n, -1, np.int64)
    board = np.full(n_trips, -1, np.int64)
    best = INF; best_s = -1
    for s in range(n):
        if T[s] < INF and egress[s] < INF and T[s] + egress[s] < best:
            best = T[s] + egress[s]; best_s = s
    t_end = c_dep[i0] + horizon if i0 < c_dep.shape[0] else 0
    for k in range(i0, c_dep.shape[0]):
        d = c_dep[k]
        if d >= best or d > t_end: break
        tr = c_trip[k]; f = c_frm[k]
        if board[tr] < 0:
            if T[f] == INF or T[f] + (min_x if rode[f] == 1 else 0) > d: continue
            board[tr] = k
        a = c_arr[k]; t = c_to[k]
        if a < T[t]:
            T[t] = a; rode[t] = 1; p_board[t] = board[tr]; p_alight[t] = k; p_walk[t] = -1
            if egress[t] < INF and a + egress[t] < best: best = a + egress[t]; best_s = t
        # Relax footpaths from every arrival, even one that didn't improve T[t]: t may hold an
        # equal-or-earlier *walking* label, and footpaths are not transitive.
        for j in range(fp_ptr[t], fp_ptr[t + 1]):
            o = fp_to[j]; w = a + fp_s[j] + min_x
            if w < T[o]:
                T[o] = w; rode[o] = 0; p_walk[o] = t; p_board[o] = board[tr]; p_alight[o] = k
                if egress[o] < INF and w + egress[o] < best: best = w + egress[o]; best_s = o
    return best, best_s, T, p_board, p_alight, p_walk
