import numpy as np
from njcommute.routing import csa


def run(conns, n_stops, T0, egress, footpaths=()):
    conns = sorted(conns, key=lambda c: c[2])
    trip, frm, dep, to, arr = (np.array(x, np.int64) for x in zip(*[(c[0], c[1], c[2], c[3], c[4]) for c in conns]))
    fp = sorted(footpaths); f = np.array([x[0] for x in fp], np.int64)
    ptr = np.searchsorted(f, np.arange(n_stops + 1)).astype(np.int64)
    return csa.scan(dep, arr, frm, to, trip, trip.max() + 1, np.array(T0, np.int64),
                    ptr, np.array([x[1] for x in fp], np.int64), np.array([x[2] for x in fp], np.int64),
                    np.array(egress, np.int64), 0, 60, 4 * 3600)


I = csa.INF


def test_direct_ride():
    # trip 0: stop 0 @100 -> stop 1 @200 -> stop 2 @300
    best, s, *_ = run([(0, 0, 100, 1, 200), (0, 1, 200, 2, 300)], 3, [0, I, I], [I, I, 30])
    assert (best, s) == (330, 2)


def test_transfer_needs_min_transfer_time():
    conns = [(0, 0, 100, 1, 200),            # arrive stop 1 at 200
             (1, 1, 230, 2, 300),            # only 30 s later: too tight (min 60)
             (2, 1, 300, 2, 400)]            # this one works
    best, *_ = run(conns, 3, [0, I, I], [I, I, 0])
    assert best == 400


def test_footpath_transfer():
    conns = [(0, 0, 100, 1, 200), (1, 2, 400, 3, 500)]
    best, *_ = run(conns, 4, [0, I, I, I], [I, I, I, 0], footpaths=[(1, 2, 100)])
    assert best == 500       # 200 + 100 walk + 60 slack = 360 <= 400


def test_egress_without_riding():
    best, s, *_ = run([(0, 0, 100, 1, 200)], 2, [0, I], [50, I])
    assert (best, s) == (50, 0)


def test_footpath_relaxed_even_when_stop_already_reached_on_foot():
    # stop 1 is reached on foot at 150 (via stop 3's footpath); the ride also gets there at 200.
    # Stop 2 is only a footpath away from stop 1, so the ride's arrival must still be relaxed.
    conns = [(0, 3, 50, 4, 90), (1, 0, 100, 1, 200)]
    best, *_ = run(conns, 5, [0, I, I, 0, I], [I, I, 0, I, I], footpaths=[(1, 2, 30), (4, 1, 0)])
    assert best == 200 + 30 + 60
