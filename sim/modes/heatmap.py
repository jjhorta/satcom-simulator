"""
Heatmap mode: vectorized global coverage heatmap generation.
"""

import csv
import numpy as np
from skyfield.api import EarthSatellite, load
from skyfield.framelib import itrs

from ..physics import calculate_sso_inclination
from ..constellation import generate_walker_delta_tles, generate_multi_shell_tles
from ..constants import COMMS_PAYLOADS, KNOWN_CONSTELLATIONS
from ..plots.heatmap import save_heatmap_plot


def run_heatmap(args):
    """Generate global coverage heatmap with vectorized physics"""
    import json as _json
    print(f"🗺️  Generating heatmap (resolution: {args.res}° grid)...")

    ts = load.timescale()
    t0 = ts.utc(2024, 1, 1, 12, 0, 0)

    # ── Multi-shell path ────────────────────────────────────────────────────
    shells_cfg = None
    if getattr(args, 'constellation', None):
        shells_cfg = KNOWN_CONSTELLATIONS[args.constellation]
        print(f"🌐 Multi-shell preset: '{args.constellation}' ({len(shells_cfg)} shells)")
    elif getattr(args, 'shells', None):
        try:
            shells_cfg = _json.loads(args.shells)
        except Exception as e:
            print(f"❌ --shells JSON parse error: {e}")
            return

    if shells_cfg is not None:
        constellation_name = (
            getattr(args, 'constellation_name', None)
            or getattr(args, 'constellation', None)
            or 'custom'
        )
        # Normalise shell dicts
        normalised = []
        for sh in shells_cfg:
            normalised.append({
                'sats':        sh.get('sats', sh.get('num_sats', 12)),
                'planes':      sh.get('planes', sh.get('num_planes', 3)),
                'inclination': sh.get('inclination', sh.get('inc', 87.0)),
                'altitude_km': sh.get('altitude_km', sh.get('alt', sh.get('altitude', 600.0))),
                'phasing':     sh.get('phasing', 1),
            })
        tles_multi, _shell_map, _shell_meta = generate_multi_shell_tles(normalised)
        max_sats = getattr(args, 'max_sats', 250)
        tles_multi = tles_multi[:max_sats]
        total_sats = sum(sh['sats'] for sh in normalised)
        sats_list = [EarthSatellite(l1, l2, n, ts) for n, l1, l2 in tles_multi]
        walker_suffix = f"multi_{constellation_name}_{total_sats}sats"
        print(f"🌐 Multi-shell: {len(sats_list)} satellites across {len(normalised)} shells (rendering {len(sats_list)} of {total_sats})")
    else:
        # ── Single-shell path ───────────────────────────────────────────────
        if args.sso:
            inc = calculate_sso_inclination(args.altitude)
            print(f"🛰️  SSO Mode: Using inclination {inc:.2f}° for {args.altitude}km altitude")
        else:
            inc = args.inclination
        tles_single = generate_walker_delta_tles(args.sats, args.planes, inc, args.altitude, args.phasing)
        sats_list = [EarthSatellite(l1, l2, n, ts) for n, l1, l2 in tles_single]
        walker_suffix = f"walker_{int(inc)}_{args.sats}_{args.planes}"

    # ── Grid generation (latlon or h3) ────────────────
    grid_mode = getattr(args, 'grid', 'latlon')
    h3_res = getattr(args, 'h3_res', 4)
    if grid_mode == 'h3':
        from sim.grid import generate_grid
        h3_cells = generate_grid('h3', h3_res=h3_res)
        grid_points = np.array([[c['lat'], c['lon']] for c in h3_cells])
        print(f"📊 H3 Grid: {len(grid_points)} cells at res {h3_res}")
        lats = np.unique(grid_points[:, 0])
        lons = np.unique(grid_points[:, 1])
        lon_grid, lat_grid = np.meshgrid(lons, lats)
    else:
        lats = np.arange(-90, 91, args.res)
        lons = np.arange(-180, 181, args.res)
        lon_grid, lat_grid = np.meshgrid(lons, lats)
        grid_points = np.column_stack([lat_grid.ravel(), lon_grid.ravel()])
        print(f"📊 Grid: {len(grid_points)} points at {args.res}° resolution")
    # ── Shape filter (optional) ──────────────────────────────
    shape_path = getattr(args, 'shape', None)
    if shape_path:
        from ..grid import load_shape_geojson, filter_grid_by_shape
        shape_data = load_shape_geojson(shape_path)
        if shape_data:
            grid_points = [{"lat": float(p[0]), "lon": float(p[1])} for p in grid_points]
            grid_points = filter_grid_by_shape(grid_points, shape_data)
            if len(grid_points) == 0:
                print("  No grid points inside shape. Nothing to simulate.")
                return
            # Convert back to numpy for downstream computation
            grid_points = np.array([[p["lat"], p["lon"]] for p in grid_points])
            # Rebuild meshgrid if needed
            lats = np.unique(grid_points[:, 0])
            lons = np.unique(grid_points[:, 1])
            lon_grid, lat_grid = np.meshgrid(lons, lats)
    

    print(f"📊 Grid: {len(grid_points)} points")

    steps = 60
    times = [ts.utc(t0.utc.year, t0.utc.month, t0.utc.day,
                    t0.utc.hour, t0.utc.minute + i * 12) for i in range(steps)]

    lat_rad = np.radians(grid_points[:, 0])
    lon_rad = np.radians(grid_points[:, 1])
    obs_x = np.cos(lat_rad) * np.cos(lon_rad)
    obs_y = np.cos(lat_rad) * np.sin(lon_rad)
    obs_z = np.sin(lat_rad)
    obs_vecs = np.stack((obs_x, obs_y, obs_z), axis=1)

    coverage_counts = np.zeros(len(grid_points), dtype=np.int32)
    chunk_size = 5000

    R_earth = 6378.137
    # For multi-shell use the average altitude; for single-shell use args.altitude
    if shells_cfg is not None:
        avg_altitude = sum(sh['altitude_km'] for sh in normalised) / len(normalised)
    else:
        avg_altitude = args.altitude
    r_sat = R_earth + avg_altitude
    min_elev = getattr(args, 'min_elev', 10.0)
    elev_rad = np.radians(min_elev)

    cos_elev = np.cos(elev_rad)
    sin_rho = (R_earth / r_sat) * cos_elev
    sin_rho = np.clip(sin_rho, -1.0, 1.0)
    rho = np.arcsin(sin_rho)
    lambda_angle = np.pi / 2 - elev_rad - rho
    min_cos_angle = np.cos(lambda_angle)

    print(f"🎯 Using minimum elevation: {min_elev}° (cos threshold: {min_cos_angle:.3f}, angle: {np.degrees(lambda_angle):.1f}°)")
    print("⚠️  NOTE: Heatmap shows GEOMETRIC coverage (elevation angle only)")
    print("   For accurate link budget analysis, use 'sky' mode for specific locations")
    print(f"⏱️  Simulating {steps} timesteps over {steps*12} minutes...")

    for t_idx, t in enumerate(times):
        positions = [s.at(t).frame_xyz(itrs).km for s in sats_list]
        sat_pos = np.column_stack(positions).T

        sat_norm = sat_pos / np.linalg.norm(sat_pos, axis=1)[:, np.newaxis]

        # ── Feeder link check (two-link availability) ──────────────────────
        use_dualhop = bool(getattr(args, "dual_hop", False)) or bool(getattr(args, "gateways", None))
        gw_sees_sat = np.ones(sat_norm.shape[0], dtype=bool)  # default: assume feeder OK
        if use_dualhop:
            # Resolve gateway positions from args or default list
            gw_pairs = []
            gw_arg = getattr(args, "gateways", None)
            if gw_arg:
                gw_pairs = [tuple(float(x) for x in g.split(",")) for g in gw_arg.split(";")]
            else:
                try:
                    from ..ground_stations import load_gateways
                    from ..config import get_settings
                    settings = get_settings()
                    for gw_obj in load_gateways(settings.outputs_dir):
                        if gw_obj.enabled and "vdes" in gw_obj.freq_bands:
                            gw_pairs.append((gw_obj.latitude, gw_obj.longitude))
                except Exception:
                    pass
            if gw_pairs:
                gw_cart = np.zeros((len(gw_pairs), 3))
                for gi, (glat, glon) in enumerate(gw_pairs):
                    glat_r, glon_r = np.radians(glat), np.radians(glon)
                    gw_cart[gi] = [np.cos(glat_r)*np.cos(glon_r),
                                   np.cos(glat_r)*np.sin(glon_r),
                                   np.sin(glat_r)]
                # For each satellite, is it visible by any gateway?
                gw_sees_sat = np.zeros(sat_norm.shape[0], dtype=bool)
                for si in range(sat_norm.shape[0]):
                    for gi in range(len(gw_pairs)):
                        cos_angle = np.dot(sat_norm[si], gw_cart[gi])
                        elev = 90.0 - np.degrees(np.arccos(cos_angle))
                        if elev > 5.0:  # gateway min elevation
                            gw_sees_sat[si] = True
                            break

        for i in range(0, len(grid_points), chunk_size):
            end = min(i + chunk_size, len(grid_points))
            chunk_obs = obs_vecs[i:end]
            cos_sim = np.dot(chunk_obs, sat_norm.T)
            max_cos = np.max(cos_sim, axis=1)
            visible_mask = max_cos > min_cos_angle
            feeder_mask = np.any(gw_sees_sat[None, :], axis=1) if args.gateways else visible_mask
            # two-link: user visible AND feeder link available
            if args.gateways:
                # Need at least one gateway that sees the sat
                combined_mask = visible_mask.copy()
                for si in range(sat_norm.shape[0]):
                    if not gw_sees_sat[si]:
                        # No gateway can reach this sat — remove coverage
                        combined_mask = np.where(
                            (cos_sim[:, si] > min_cos_angle) & ~gw_sees_sat[None, :],
                            combined_mask,
                            combined_mask
                        )
                # More efficient: sat is only useful if visible AND has feeder
                sat_useful = visible_mask & gw_sees_sat.any()
                coverage_counts[i:end] += sat_useful.astype(np.int32) if len(sat_useful.shape) > 1 else np.full(len(visible_mask), np.any(gw_sees_sat), dtype=np.int32)
            else:
                coverage_counts[i:end] += visible_mask.astype(np.int32)

        if (t_idx + 1) % 10 == 0:
            print(f"  Processed {t_idx + 1}/{steps} timesteps...")

    availability_pct_flat = (coverage_counts / steps) * 100.0
    coverage_grid = availability_pct_flat.reshape(lat_grid.shape)

    csv_filename = f"heatmap_{args.comms}_{walker_suffix}.csv"

    with open(csv_filename, 'w', newline='') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=['latitude', 'longitude', 'availability_pct', 'wkt_geom'])
        writer.writeheader()
        for (lat, lon), avail in zip(grid_points, availability_pct_flat):
            writer.writerow({
                'latitude': f"{lat:.2f}",
                'longitude': f"{lon:.2f}",
                'availability_pct': f"{avail:.1f}",
                'wkt_geom': f"POINT({lon} {lat})"
            })

    print(f"💾 Saved: {csv_filename} (with WKT geometry for QGIS)")

    img_filename = f"heatmap_{args.comms}_{walker_suffix}.png"
    title = f"Coverage Heatmap | {COMMS_PAYLOADS[args.comms]['desc']} | {walker_suffix}"
    save_heatmap_plot(lat_grid, lon_grid, coverage_grid, img_filename, title,
                      COMMS_PAYLOADS[args.comms]['desc'])
    # ── GeoJSON + QGIS style export ───────────────────────────────────────
    geojson_filename = f"heatmap_{args.comms}_{walker_suffix}.geojson"
    from ..exports.geojson import write_heatmap_geojson
    from ..exports.qml import write_qml
    write_heatmap_geojson(lat_grid, lon_grid, coverage_grid, geojson_filename, title, args.res)
    write_qml(geojson_filename, "heatmap")
