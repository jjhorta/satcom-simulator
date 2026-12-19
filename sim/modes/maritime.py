"""
maritime mode: per-vessel connectivity of a synthetic fleet.

A fleet of vessels sails back and forth along real shipping lanes
(sim.fleet). For every time step a vessel is "connected" if at least one
satellite is above --min-elev; the serving satellite is the highest one.
Outputs:
  maritime_<name>_<dur>min.csv   one row per vessel per step
  maritime_<name>_<dur>min.json  fleet summary + per-vessel stats + tracks
Metrics: availability %, number and longest gap, handovers (serving satellite
changes while connected on consecutive steps), mean visible satellites.
Resolution is --step minutes: gaps shorter than one step are not seen.
"""

import csv
import json as _json
import numpy as np
from skyfield.api import load
from skyfield.framelib import itrs

from ..fleet import generate_fleet, vessel_positions, lane_names
from .animate import build_satellites

R_EARTH_KM = 6378.137


def _ecef(lat_deg, lon_deg, r=R_EARTH_KM):
    la, lo = np.radians(lat_deg), np.radians(lon_deg)
    return np.stack([r * np.cos(la) * np.cos(lo), r * np.cos(la) * np.sin(lo), r * np.sin(la)], axis=-1)


def elevations(sat_xyz, vessel_lat, vessel_lon):
    """sat_xyz (n_sats, 3); vessel (n_vessels,) -> elevation deg (n_vessels, n_sats), spherical Earth."""
    o = _ecef(vessel_lat, vessel_lon)                      # (V,3)
    rel = sat_xyz[None, :, :] - o[:, None, :]              # (V,S,3)
    up = o / np.linalg.norm(o, axis=1, keepdims=True)
    sin_el = np.einsum('vsk,vk->vs', rel, up) / np.linalg.norm(rel, axis=2)
    return np.degrees(np.arcsin(np.clip(sin_el, -1, 1)))


def _gaps(connected: np.ndarray, step: float) -> list[float]:
    """Durations (min) of consecutive disconnected runs."""
    gaps, run = [], 0
    for c in connected:
        if c:
            if run:
                gaps.append(run * step)
            run = 0
        else:
            run += 1
    if run:
        gaps.append(run * step)
    return gaps


def compute_maritime(args):
    ts = load.timescale()
    sats, _, name = build_satellites(args, ts)
    lanes_arg = [x.strip() for x in args.lanes.split(',')] if args.lanes else None
    fleet, lane_objs = generate_fleet(args.vessels, lanes_arg, args.speed_kn, args.seed)

    n_steps = int(args.duration // args.step) + 1
    minutes = [i * args.step for i in range(n_steps)]
    vlat, vlon = vessel_positions(fleet, lane_objs, minutes)

    times = ts.utc(2024, 1, 1, 12, [float(m) for m in minutes], 0)
    sat_xyz = np.stack([s.at(times).frame_xyz(itrs).km for s in sats], axis=0)   # (S,3,T)

    V = len(fleet)
    vis = np.zeros((n_steps, V), dtype=int)
    serving = np.full((n_steps, V), -1, dtype=int)
    best_el = np.full((n_steps, V), np.nan)
    for i in range(n_steps):
        el = elevations(sat_xyz[:, :, i], vlat[i], vlon[i])        # (V,S)
        ok = el >= args.min_elev
        vis[i] = ok.sum(axis=1)
        top = el.argmax(axis=1)
        has = vis[i] > 0
        serving[i, has] = top[has]
        best_el[i, has] = el[np.arange(V), top][has]

    connected = vis > 0
    vessels = []
    for j, v in enumerate(fleet):
        c = connected[:, j]
        gaps = _gaps(c, args.step)
        s = serving[:, j]
        handovers = int(sum(1 for i in range(1, n_steps) if c[i] and c[i - 1] and s[i] != s[i - 1]))
        vessels.append({
            'id': v['id'], 'lane': v['lane'],
            'availability_pct': round(100.0 * c.mean(), 1),
            'gap_count': len(gaps),
            'longest_gap_min': max(gaps) if gaps else 0,
            'mean_gap_min': round(float(np.mean(gaps)), 1) if gaps else 0,
            'handovers': handovers,
            'mean_visible_sats': round(float(vis[:, j].mean()), 2),
            'track': [[minutes[i], round(float(vlat[i, j]), 3), round(float(vlon[i, j]), 3), int(c[i])]
                      for i in range(n_steps)],
        })

    all_gaps = [g for j in range(V) for g in _gaps(connected[:, j], args.step)]
    summary = {
        'constellation': name, 'n_sats': len(sats), 'n_vessels': V,
        'duration_min': args.duration, 'step_min': args.step, 'min_elev_deg': args.min_elev,
        'speed_kn': args.speed_kn, 'seed': args.seed,
        'lanes': sorted({v['lane'] for v in fleet}),
        'fleet_availability_pct': round(100.0 * connected.mean(), 1),
        'worst_vessel_availability_pct': min(v['availability_pct'] for v in vessels),
        'longest_gap_min': max(all_gaps) if all_gaps else 0,
        'total_handovers': sum(v['handovers'] for v in vessels),
    }
    return summary, vessels, (minutes, vlat, vlon, vis, serving, best_el, sats, fleet)


def run_maritime(args):
    print(f"🚢 Maritime fleet connectivity ({args.vessels} vessels, {args.duration} min, step {args.step} min)...")
    try:
        summary, vessels, raw = compute_maritime(args)
    except ValueError as e:
        print(f"   Maritime failed: {e}")
        raise SystemExit(2)
    minutes, vlat, vlon, vis, serving, best_el, sats, fleet = raw

    base = f"maritime_{summary['constellation']}_{args.duration}min"
    with open(f"{base}.csv", 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['vessel_id', 'lane', 'timestamp_min', 'lat', 'lon',
                    'visible_sats', 'serving_sat', 'elevation_deg', 'connected'])
        for i, t in enumerate(minutes):
            for j, v in enumerate(fleet):
                k = serving[i, j]
                w.writerow([v['id'], v['lane'], t, round(float(vlat[i, j]), 4), round(float(vlon[i, j]), 4),
                            int(vis[i, j]), sats[k].name if k >= 0 else '',
                            round(float(best_el[i, j]), 1) if k >= 0 else '', int(k >= 0)])
    with open(f"{base}.json", 'w') as f:
        _json.dump({'summary': summary, 'vessels': vessels}, f, separators=(',', ':'))

    print(f"   Fleet availability {summary['fleet_availability_pct']}% "
          f"(worst vessel {summary['worst_vessel_availability_pct']}%), "
          f"longest gap {summary['longest_gap_min']} min, handovers {summary['total_handovers']}")
    print(f"\n✅ Maritime simulation complete → {base}.csv, {base}.json")
