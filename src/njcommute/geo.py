"""Small geometry helpers shared by every module (one local projection, one distance)."""
import numpy as np

LAT0 = 40.5
M_PER_DEG_X = 111320 * np.cos(np.radians(LAT0))
M_PER_DEG_Y = 110540
MPH_TO_MPS = 0.44704


def project(lon, lat):
    """Lon/lat -> local metres (equirectangular around NJ; <0.5% error in the region)."""
    return np.c_[np.asarray(lon) * M_PER_DEG_X, np.asarray(lat) * M_PER_DEG_Y]


def metres(lat1, lon1, lat2, lon2):
    return np.hypot((np.asarray(lon2) - lon1) * M_PER_DEG_X, (np.asarray(lat2) - lat1) * M_PER_DEG_Y)


def hms(s: int) -> str:
    return f"{int(s) // 3600:02d}:{int(s) % 3600 // 60:02d}"


def parse_hm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 3600 + int(m) * 60
