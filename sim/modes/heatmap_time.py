"""
heatmap-time mode: revisit time heatmap.

For each grid point, tracks coverage intervals over the simulation window
and computes revisit statistics: minimum, maximum, and mean gap between
successive coverage passes.

Outputs:
  - CSV with per-point revisit stats
  - PNG heatmap of mean revisit time
  - GeoJSON + QGIS style
"""

import csv
import numpy as np
from skyfield.api import EarthSatellite, load
from skyfield.framelib import itrs

from ..physics import calculate_sso_inclination
from ..constellation import generate_walker_tles, generate_multi_shell_tles
from ..constants import COMMS_PAYLOADS, KNOWN_CONSTELLATIONS
from ..plots.heatmap import save_heatmap_plot


def run_heatmap_time(args):
    """Generate revisit-time heatmap: min/mean/max gap between passes."""
    import json as _json
    print(f"⏱️  Generating revisit-time heatmap (resolution: {args.res} deg grid)...")

    ts = load.timescale()
    t0 = ts.utc(2024, 1, 1, 12, 0, 0)

    # -- Multi-shell path --
    shells_cfg = None
    if getattr(args, 'constellation', None):
        shells_cfg = KNOWN_CONSTELLATIONS[args.constellation]
        print(f"  Multi-shell preset: '{args.constellation}' ({len(shells_cfg)} shells)")
    elif getattr(args, 'shells', None):
        try:
            shells_cfg = _json.loads(args.shells)
        except Exception as e:
            print(f"  --shells JSON parse error: {e}")
            return

    if shells_cfg is not None:
        constellation_name = (
            getattr(args, 'constellation_name', None)
            or getattr(args, 'constellation', None)
            or 'custom'
        )
        normalised = []
        for sh in shells_cfg:
            normalised.append({
                'sats':        sh.get('sats', sh.get('num_sats', 12)),
                'planes':      sh.get('planes', sh.get('num_planes', 3)),
                'inclination': sh.get('inclination', sh.get('inc', 87.0)),
                'altitude_km': sh.get('altitude_km', sh.get('alt', sh.get('altitude', 600.0))),
                'phasing':     sh.get('phasing', 1),
            'raan_offset_deg': sh.get('raan_offset_deg', 0.0),
            })
        tles_multi, _shell_map, _shell_meta = generate_multi_shell_tles(normalised)
        max_sats = getattr(args, 'max_sats', 250)
        tles_multi = tles_multi[:max_sats]
        total_sats = sum(sh['sats'] for sh in normalised)
        sats_list = [EarthSatellite(l1, l2, n, ts) for n, l1, l2 in tles_multi]
        walker_suffix = f"multi_{constellation_name}_{total_sats}sats"
        print(f"  Multi-shell: {len(sats_list)} sats across {len(normalised)} shells")
    else:
        if args.sso:
            inc = calculate_sso_inclination(args.altitude)
        else:
            inc = args.inclination
        tles_single = generate_walker_tles(args.sats, args.planes, inc, args.altitude, args.phasing, pattern=getattr(args, 'pattern', None))
        sats_list = [EarthSatellite(l1, l2, n, ts) for n, l1, l2 in tles_single]
        walker_suffix = f"walker_{int(inc)}_{args.sats}_{args.planes}"

    # -- Grid --
    grid_mode = getattr(args, 'grid', 'latlon')
    if grid_mode == 'h3':
        from sim.grid import generate_grid as _gen_grid
        h3_cells = _gen_grid('h3', h3_res=getattr(args, 'h3_res', 4))
        grid_points = np.array([[c['lat'], c['lon']] for c in h3_cells])
        lats = np.unique(grid_points[:, 0])
        lons = np.unique(grid_points[:, 1])
        lon_grid, lat_grid = np.meshgrid(lons, lats)
    else:
        lats = np.arange(-90, 91, args.res)
        lons = np.arange(-180, 181, args.res)
        lon_grid, lat_grid = np.meshgrid(lons, lats)
        grid_points = np.column_stack([lat_grid.ravel(), lon_grid.ravel()])

    print(f"  Grid: {len(grid_points)} points at {args.res} deg resolution")

    # -- Shape filter --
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
            grid_points = np.array([[p["lat"], p["lon"]] for p in grid_points])
            lats = np.unique(grid_points[:, 0])
            lons = np.unique(grid_points[:, 1])
            lon_grid, lat_grid = np.meshgrid(lons, lats)

    print(f"  Grid: {len(grid_points)} points")

    # -- Geometry setup --
    steps = 60
    step_min = 12
    times = [ts.utc(t0.utc.year, t0.utc.month, t0.utc.day,
                    t0.utc.hour, t0.utc.minute + i * step_min) for i in range(steps)]

    lat_rad = np.radians(grid_points[:, 0])
    lon_rad = np.radians(grid_points[:, 1])
    obs_x = np.cos(lat_rad) * np.cos(lon_rad)
    obs_y = np.cos(lat_rad) * np.sin(lon_rad)
    obs_z = np.sin(lat_rad)
    obs_vecs = np.stack((obs_x, obs_y, obs_z), axis=1)

    R_earth = 6378.137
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

    print(f"  Min elevation: {min_elev} deg | Step: {step_min} min | Window: {steps * step_min} min")
    print(f"  Simulating {steps} timesteps...")

    coverage_ts = np.zeros((len(grid_points), steps), dtype=bool)
    chunk_size = 5000

    for t_idx, t in enumerate(times):
        positions = [s.at(t).frame_xyz(itrs).km for s in sats_list]
        sat_pos = np.column_stack(positions).T
        sat_norm = sat_pos / np.linalg.norm(sat_pos, axis=1)[:, np.newaxis]
        n_sats = sat_norm.shape[0]

        # -- Architecture & feeder-link --
        architecture = str(getattr(args, "architecture", "regenerative-isl"))
        dual_hop = bool(getattr(args, "dual_hop", False))
        use_dualhop = (
            architecture in ("bentpipe", "regenerative-isl")
            or bool(getattr(args, "dual_hop", False))
            or bool(getattr(args, "gateways", None))
        )
        gw_sees_sat = np.ones(n_sats, dtype=bool)
        gw_cart = None
        if use_dualhop:
            gw_pairs = []
            gw_arg = getattr(args, "gateways", None)
            if gw_arg:
                gw_pairs = [tuple(float(x) for x in g.split(",")) for g in gw_arg.split(";")]
            else:
                try:
                    from ..ground_stations import DEFAULT_GATEWAYS
                    for gw_obj in DEFAULT_GATEWAYS:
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
                gw_min_elev_rad = np.radians(5.0)
                gw_cos_elev = np.cos(gw_min_elev_rad)
                gw_sin_rho_gw = (R_earth / r_sat) * gw_cos_elev
                gw_sin_rho_gw = np.clip(gw_sin_rho_gw, -1.0, 1.0)
                gw_rho_gw = np.arcsin(gw_sin_rho_gw)
                gw_lambda_gw = np.pi / 2 - gw_min_elev_rad - gw_rho_gw
                gw_min_cos = np.cos(gw_lambda_gw)
                cos_angles = sat_norm @ gw_cart.T
                gw_sees_sat = np.any(cos_angles > gw_min_cos, axis=1)

        for i in range(0, len(grid_points), chunk_size):
            end = min(i + chunk_size, len(grid_points))
            chunk_obs = obs_vecs[i:end]
            cos_sim = np.dot(chunk_obs, sat_norm.T)
            max_cos = np.max(cos_sim, axis=1)
            visible_mask = max_cos > min_cos_angle

            if architecture == "bentpipe":
                sat_has_feeder = gw_sees_sat
                usable = cos_sim[:, sat_has_feeder]
                if usable.shape[1] > 0:
                    point_covered = np.any(usable > min_cos_angle, axis=1)
                else:
                    point_covered = np.zeros(end - i, dtype=bool)
            elif architecture == "store-forward":
                # --dual-hop: custody node must also reach a gateway (the flag
                # was computed above but never read on this branch, so it used
                # to change nothing).
                if dual_hop and gw_cart is None:
                    point_covered = np.zeros(end - i, dtype=bool)   # no gateways
                elif dual_hop:
                    usable = cos_sim[:, gw_sees_sat]
                    point_covered = (np.any(usable > min_cos_angle, axis=1)
                                     if usable.shape[1] > 0
                                     else np.zeros(end - i, dtype=bool))
                else:
                    point_covered = visible_mask
            else:
                n_gw = int(gw_sees_sat.sum())
                if n_gw > 0 and n_sats > 1:
                    point_covered = visible_mask
                else:
                    point_covered = np.zeros(end - i, dtype=bool)

            coverage_ts[i:end, t_idx] = point_covered

        if (t_idx + 1) % 10 == 0:
            print(f"  Processed {t_idx + 1}/{steps} timesteps...")

    # -- Revisit time computation --
    print("  Computing revisit statistics...")

    revisit_min = np.full(len(grid_points), np.nan)
    revisit_max = np.full(len(grid_points), np.nan)
    revisit_mean = np.full(len(grid_points), np.nan)
    contact_min = np.full(len(grid_points), np.nan)
    contact_max = np.full(len(grid_points), np.nan)
    contact_mean = np.full(len(grid_points), np.nan)
    avail_pct = np.zeros(len(grid_points))

    for p_idx in range(len(grid_points)):
        ts_series = coverage_ts[p_idx]
        avail_pct[p_idx] = float(ts_series.mean()) * 100.0

        diffs = np.diff(ts_series.astype(int))
        starts = np.where(diffs == 1)[0] + 1  # coverage starts
        ends = np.where(diffs == -1)[0] + 1    # coverage ends

        if ts_series[0]:
            starts = np.concatenate([[0], starts])
        if ts_series[-1]:
            ends = np.concatenate([ends, [len(ts_series)]])

        # --- Contact window duration ---
        if len(ends) > 0:
            durations = []
            for k in range(min(len(starts), len(ends))):
                dur = ends[k] - starts[k]
                if dur > 0:
                    durations.append(dur)
            if durations:
                dur_arr = np.array(durations) * step_min
                contact_min[p_idx] = float(dur_arr.min())
                contact_max[p_idx] = float(dur_arr.max())
                contact_mean[p_idx] = float(dur_arr.mean())

        # --- Revisit time (gap between passes) ---
        if len(starts) < 2 or len(ends) < 1:
            continue

        gaps_steps = []
        for k in range(1, min(len(starts), len(ends) + 1)):
            if k < len(starts) and k - 1 < len(ends):
                gap = starts[k] - ends[k - 1]
                if gap > 0:
                    gaps_steps.append(gap)

        if gaps_steps:
            gaps_min_arr = np.array(gaps_steps) * step_min
            revisit_min[p_idx] = float(gaps_min_arr.min())
            revisit_max[p_idx] = float(gaps_min_arr.max())
            revisit_mean[p_idx] = float(gaps_min_arr.mean())

    # Continuous coverage -> revisit = 0
    continuous = (avail_pct >= 99.9) & np.isnan(revisit_mean)
    revisit_mean[continuous] = 0.0
    revisit_min[continuous] = 0.0
    revisit_max[continuous] = 0.0
    if np.isnan(contact_min[continuous]).any():
        contact_min[continuous] = 720.0  # full window
        contact_max[continuous] = 720.0
        contact_mean[continuous] = 720.0

    revisit_grid = revisit_mean.reshape(lat_grid.shape)

    # -- CSV output --
    suffix = f"{walker_suffix}_{architecture}"
    csv_filename = f"revisit_{args.comms}_{suffix}.csv"

    with open(csv_filename, 'w', newline='') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=[
            'latitude', 'longitude', 'availability_pct',
            'revisit_min_min', 'revisit_max_min', 'revisit_mean_min',
            'contact_min_min', 'contact_max_min', 'contact_mean_min',
            'wkt_geom'
        ])
        writer.writeheader()
        for (lat, lon), a, r_min, r_max, r_mean, c_min, c_max, c_mean in zip(
            grid_points, avail_pct,
            revisit_min, revisit_max, revisit_mean,
            contact_min, contact_max, contact_mean
        ):
            writer.writerow({
                'latitude': f"{lat:.2f}",
                'longitude': f"{lon:.2f}",
                'availability_pct': f"{a:.1f}",
                'revisit_min_min': f"{r_min:.1f}" if not np.isnan(r_min) else "",
                'revisit_max_min': f"{r_max:.1f}" if not np.isnan(r_max) else "",
                'revisit_mean_min': f"{r_mean:.1f}" if not np.isnan(r_mean) else "",
                'contact_min_min': f"{c_min:.1f}" if not np.isnan(c_min) else "",
                'contact_max_min': f"{c_max:.1f}" if not np.isnan(c_max) else "",
                'contact_mean_min': f"{c_mean:.1f}" if not np.isnan(c_mean) else "",
                'wkt_geom': f"POINT({lon} {lat})",
            })

    print(f"  Saved: {csv_filename}")

    # -- Image output --
    img_filename = f"revisit_{args.comms}_{suffix}.png"
    arch_label = architecture.replace("-", " ").title()
    title = f"Revisit Time | {COMMS_PAYLOADS[args.comms]['desc']} | {suffix} | {arch_label}"
    save_heatmap_plot(lat_grid, lon_grid, revisit_grid, img_filename, title,
                      COMMS_PAYLOADS[args.comms]['desc'])
    print(f"  Saved: {img_filename}")

    # -- GeoJSON + QML --
    geojson_filename = f"revisit_{args.comms}_{suffix}.geojson"
    from ..exports.geojson import write_heatmap_geojson
    from ..exports.qml import write_qml
    write_heatmap_geojson(lat_grid, lon_grid, revisit_grid, geojson_filename, title, args.res)
    write_qml(geojson_filename, "revisit")
    print(f"  GeoJSON: {geojson_filename}")
