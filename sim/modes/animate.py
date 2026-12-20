"""
animate mode: constellation time-lapse as a compact JSON frame file.

Propagates the constellation over a time window and writes, per timestep, the
sub-satellite point of every satellite plus the footprint radius for the
requested minimum elevation. The browser plays the JSON (no ffmpeg / Basemap
needed). Optional GIF export reuses AnimationEngine.render_to_video (needs
Basemap + Pillow).

Output JSON:
  {"meta": {...}, "sats": ["SAT-001", ...],
   "frames": [{"t_min": 0, "lat": [...], "lon": [...]}, ...]}
"""

import json as _json
import math
import numpy as np
from skyfield.api import EarthSatellite, load

from ..animation import AnimationEngine
from ..constants import KNOWN_CONSTELLATIONS
from ..constellation import generate_walker_tles, generate_multi_shell_tles
from ..physics import calculate_sso_inclination

R_EARTH_KM = 6378.137


def footprint_radius_km(altitude_km: float, min_elev_deg: float) -> float:
    """Ground radius of a satellite footprint for a minimum elevation angle."""
    e = math.radians(min_elev_deg)
    lam = math.acos(R_EARTH_KM * math.cos(e) / (R_EARTH_KM + altitude_km)) - e
    return R_EARTH_KM * lam


def build_satellites(args, ts):
    """Return (EarthSatellite list, altitude_km per sat, constellation name)."""
    shells_cfg = None
    name = 'custom'
    if getattr(args, 'constellation', None):
        shells_cfg = KNOWN_CONSTELLATIONS[args.constellation]
        name = args.constellation
    elif getattr(args, 'shells', None):
        shells_cfg = _json.loads(args.shells)

    if shells_cfg is not None:
        name = getattr(args, 'constellation_name', None) or name
        shells = [{
            'sats': sh.get('sats', sh.get('num_sats', 12)),
            'planes': sh.get('planes', sh.get('num_planes', 3)),
            'inclination': sh.get('inclination', sh.get('inc', 87.0)),
            'altitude_km': sh.get('altitude_km', sh.get('alt', sh.get('altitude', 600.0))),
            'phasing': sh.get('phasing', 1),
            'raan_offset_deg': sh.get('raan_offset_deg', 0.0),
        } for sh in shells_cfg]
        tles, shell_map, _ = generate_multi_shell_tles(shells)
        tles = tles[:getattr(args, 'max_sats', 250)]
        sats = [EarthSatellite(l1, l2, n, ts) for n, l1, l2 in tles]
        # Altitude from the TLE's own orbit is not needed: use the mean shell altitude.
        alt = float(np.mean([s['altitude_km'] for s in shells]))
        return sats, [alt] * len(sats), name

    inc = calculate_sso_inclination(args.altitude) if args.sso else args.inclination
    tles = generate_walker_tles(args.sats, args.planes, inc, args.altitude, args.phasing, pattern=getattr(args, 'pattern', None))
    sats = [EarthSatellite(l1, l2, n, ts) for n, l1, l2 in tles]
    return sats, [args.altitude] * len(sats), name


def compute_frames(args):
    """Propagate and return (meta, sat_names, frames) with plain-python values."""
    ts = load.timescale()
    sats, alts, name = build_satellites(args, ts)
    if not sats:
        raise ValueError("no satellites generated")

    n_steps = int(args.duration // args.step) + 1
    minutes = [i * args.step for i in range(n_steps)]
    times = ts.utc(2024, 1, 1, 12, [float(m) for m in minutes], 0)

    lat = np.empty((n_steps, len(sats)))
    lon = np.empty((n_steps, len(sats)))
    for j, sat in enumerate(sats):
        sp = sat.at(times).subpoint()
        lat[:, j] = sp.latitude.degrees
        lon[:, j] = sp.longitude.degrees

    frames = [{
        't_min': minutes[i],
        'lat': [round(float(v), 3) for v in lat[i]],
        'lon': [round(float(v), 3) for v in lon[i]],
    } for i in range(n_steps)]

    meta = {
        'constellation': name,
        'n_sats': len(sats),
        'n_frames': n_steps,
        'step_min': args.step,
        'duration_min': args.duration,
        'min_elev_deg': args.min_elev,
        'altitude_km': float(np.mean(alts)),
        'footprint_radius_km': round(footprint_radius_km(float(np.mean(alts)), args.min_elev), 1),
        'epoch_utc': '2024-01-01T12:00:00Z',
    }
    return meta, [s.name for s in sats], frames


def run_animate(args):
    print(f"🎞️  Generating animation frames ({args.duration} min, step {args.step} min)...")
    try:
        meta, names, frames = compute_frames(args)
    except Exception as e:
        print(f"   Animation failed: {e}")
        raise SystemExit(1)

    out = args.output or f"animation_{meta['constellation']}_{args.duration}min.json"
    with open(out, 'w') as f:
        _json.dump({'meta': meta, 'sats': names, 'frames': frames}, f, separators=(',', ':'))
    print(f"   {meta['n_sats']} sats x {meta['n_frames']} frames, "
          f"footprint radius {meta['footprint_radius_km']} km")
    print(f"\n✅ Animation data complete → {out}")

    if getattr(args, 'gif', None):
        eng = AnimationEngine(speed_multiplier=1.0)
        eng.load_timesteps(
            [fr['t_min'] for fr in frames],
            [[{'lat': a, 'lon': b} for a, b in zip(fr['lat'], fr['lon'])] for fr in frames],
        )
        eng.render_to_video(args.gif)
        print(f"   GIF → {args.gif}")
