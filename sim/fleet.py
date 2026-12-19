"""
Synthetic vessel fleet moving along named shipping lanes.

No external data: vessels are spread over the lanes in sim.constants
(SEA_ROUTES / ARCTIC_ROUTES), sail back and forth at a constant speed and
start at a random (seeded) position/direction. A future AIS import only has
to produce the same position arrays (lat/lon per vessel per time step).
"""

import math
import numpy as np

from .constants import SEA_ROUTES, ARCTIC_ROUTES

R_EARTH_KM = 6371.0
KN_TO_KMH = 1.852


def lane_names() -> list[str]:
    return list(SEA_ROUTES) + list(ARCTIC_ROUTES)


def lane_waypoints(name: str) -> list[tuple[float, float]]:
    data = SEA_ROUTES.get(name) or ARCTIC_ROUTES.get(name)
    if data is None:
        raise ValueError(f"unknown lane '{name}' (available: {', '.join(lane_names())})")
    return [(float(lat), float(lon)) for _, lat, lon in data]


def _gc_km(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R_EARTH_KM * math.asin(min(1.0, math.sqrt(a)))


def _slerp(lat1, lon1, lat2, lon2, f):
    """Great-circle interpolation; handles the antimeridian."""
    p1, l1, p2, l2 = map(math.radians, (lat1, lon1, lat2, lon2))
    v1 = np.array([math.cos(p1) * math.cos(l1), math.cos(p1) * math.sin(l1), math.sin(p1)])
    v2 = np.array([math.cos(p2) * math.cos(l2), math.cos(p2) * math.sin(l2), math.sin(p2)])
    om = math.acos(max(-1.0, min(1.0, float(v1 @ v2))))
    if om < 1e-9:
        v = v1
    else:
        v = (math.sin((1 - f) * om) * v1 + math.sin(f * om) * v2) / math.sin(om)
    return math.degrees(math.asin(max(-1.0, min(1.0, v[2])))), math.degrees(math.atan2(v[1], v[0]))


class Lane:
    """Polyline with cumulative great-circle length, queried by distance along it."""

    def __init__(self, name: str):
        self.name = name
        self.pts = lane_waypoints(name)
        self.seg = [_gc_km(*self.pts[i], *self.pts[i + 1]) for i in range(len(self.pts) - 1)]
        self.cum = np.concatenate([[0.0], np.cumsum(self.seg)])
        self.length_km = float(self.cum[-1])

    def at(self, d_km: float) -> tuple[float, float]:
        d = min(max(d_km, 0.0), self.length_km)
        i = int(np.searchsorted(self.cum, d, side='right') - 1)
        i = min(i, len(self.seg) - 1)
        f = (d - self.cum[i]) / self.seg[i] if self.seg[i] > 0 else 0.0
        return _slerp(*self.pts[i], *self.pts[i + 1], f)


def _ping_pong(s: float, length: float) -> float:
    """Fold an unbounded travelled distance onto [0, length] (back and forth)."""
    m = s % (2 * length)
    return m if m <= length else 2 * length - m


def generate_fleet(n_vessels: int, lanes: list[str] | None, speed_kn: float, seed: int) -> list[dict]:
    """Vessels spread round-robin over lanes with seeded random start offset and direction."""
    rng = np.random.default_rng(seed)
    lanes = lanes or list(SEA_ROUTES)
    objs = {n: Lane(n) for n in lanes}
    fleet = []
    for i in range(n_vessels):
        ln = objs[lanes[i % len(lanes)]]
        fleet.append({
            'id': f"V{i + 1:03d}",
            'lane': ln.name,
            'speed_kn': float(speed_kn),
            'start_km': float(rng.uniform(0, 2 * ln.length_km)),   # position on the folded path
            'dir': 1 if rng.random() < 0.5 else -1,
        })
    fleet_lanes = objs
    return fleet, fleet_lanes


def vessel_positions(fleet: list[dict], lanes: dict, minutes: list[float]) -> tuple[np.ndarray, np.ndarray]:
    """Return lat, lon arrays of shape (n_steps, n_vessels) in degrees."""
    lat = np.empty((len(minutes), len(fleet)))
    lon = np.empty_like(lat)
    for j, v in enumerate(fleet):
        ln = lanes[v['lane']]
        for i, t in enumerate(minutes):
            travelled = v['start_km'] + v['dir'] * v['speed_kn'] * KN_TO_KMH * t / 60.0
            lat[i, j], lon[i, j] = ln.at(_ping_pong(travelled, ln.length_km))
    return lat, lon
