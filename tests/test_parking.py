import math
from njcommute.transit.parking import ParkingRules


def rules(policy="open"):
    r = ParkingRules.__new__(ParkingRules); r.policy = policy
    r.by_stop = {
        "rail:1": dict(town="Millburn|Essex", res_daily=float("nan"), nonres_daily=float("nan"),
                       res_permit=1, nonres_permit=0, park_min=6),
        "rail:2": dict(town="Orange|Essex", res_daily=4, nonres_daily=4, res_permit=1, nonres_permit=1, park_min=6)}
    return r


def test_resident_only_station():
    assert math.isinf(rules().option("rail:1", "Livingston|Essex").seconds)
    assert "permit" in rules().option("rail:1", "Millburn|Essex").note


def test_daily():
    o = rules().option("rail:2", "Livingston|Essex")
    assert o.seconds == 360 and "$4" in o.note


def test_unknown_station_policy():
    assert "UNVERIFIED" in rules("open").option("rail:9", None).note
    assert math.isinf(rules("known").option("rail:9", None).seconds)
