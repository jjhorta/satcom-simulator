"""
Heatmap-RF mode: global RF link budget availability heatmap.

Like the geometric heatmap but evaluates the full RF link budget
(FSPL + rain attenuation + noise) at each grid point and counts
the fraction of time the link budget actually closes (margin > 0 dB).

Output metric: % of simulation time where:
  1. A satellite is geometrically visible (elevation >= min_elev), AND
  2. The downlink RF link budget closes (SNR margin >= 0 dB)

This produces a more realistic coverage map for high-frequency payloads
(GSM/LTE/5G/Ku-band) where path loss and rain attenuation are significant.
For VHF payloads (AIS/VDES) the result will closely match the geometric heatmap.
"""

import csv
import json as _json
from collections import defaultdict
import numpy as np
from skyfield.api import EarthSatellite, load
from skyfield.framelib import itrs

from ..physics import PhysicsEngine, calculate_sso_inclination
from ..constellation import generate_walker_tles, generate_multi_shell_tles
from ..constants import COMMS_PAYLOADS, KNOWN_CONSTELLATIONS
from ..plots.heatmap import save_heatmap_plot


def run_heatmap_rf(args):
    """Generate global RF link budget availability heatmap (vectorized)"""
    print(f"📡 Generating RF link budget heatmap (resolution: {args.res}° grid)...")
    print(f"   Payload: {args.comms} ({COMMS_PAYLOADS[args.comms]['desc']}) | Weather: {args.weather}")

    engine = PhysicsEngine(args.comms, args.weather)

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
        print(f"🌐 Multi-shell: {len(sats_list)} sats across {len(normalised)} shells (rendering {len(sats_list)} of {total_sats})")
    else:
        # ── Single-shell path ───────────────────────────────────────────────
        if args.sso:
            inc = calculate_sso_inclination(args.altitude)
            print(f"🛰️  SSO Mode: Using inclination {inc:.2f}° for {args.altitude}km altitude")
        else:
            inc = args.inclination
        tles_single = generate_walker_tles(args.sats, args.planes, inc, args.altitude, args.phasing, pattern=getattr(args, 'pattern', None))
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
    if shells_cfg is not None:
        avg_altitude = sum(sh['altitude_km'] for sh in normalised) / len(normalised)
    else:
        avg_altitude = args.altitude
    r_sat = R_earth + avg_altitude

    min_elev = getattr(args, 'min_elev', 10.0)
    elev_rad = np.radians(min_elev)

    # Geometric visibility threshold (same as regular heatmap)
    cos_elev = np.cos(elev_rad)
    sin_rho = (R_earth / r_sat) * cos_elev
    sin_rho = np.clip(sin_rho, -1.0, 1.0)
    rho = np.arcsin(sin_rho)
    lambda_angle = np.pi / 2 - elev_rad - rho
    min_cos_angle = np.cos(lambda_angle)

    payload = COMMS_PAYLOADS[args.comms]
    print(f"🎯 Min elevation: {min_elev}° | DL freq: {payload['dl_freq']} MHz | BW: {payload['bw']/1e3:.0f} kHz")
    print(f"   Sat TX: {10*np.log10(payload['sat_p_tx']*1000):.1f} dBm + G_tx: {payload['sat_g_tx']} dBi → Gnd G_rx: {payload['gnd_g_rx']} dBi | Req SNR: {payload['req_snr_dl']} dB")
    print(f"⏱️  Simulating {steps} timesteps over {steps*12} minutes...")

    # ── Demand overlay (optional) ──────────────────────────────────────
    from ..demand_overlay import build_demand_model, write_demand_report
    try:
        demand_model = build_demand_model(args)
    except (ValueError, _json.JSONDecodeError) as e:
        print(f"   --demand error: {e}")
        raise SystemExit(2)
    capacity = defaultdict(float) if demand_model is not None else None
    if demand_model is not None:
        bw_hz = float(payload["bw"])
        print(f"   Demand overlay: profile '{demand_model.profile_name}'")

    for t_idx, t in enumerate(times):
        positions = [s.at(t).frame_xyz(itrs).km for s in sats_list]
        sat_pos = np.column_stack(positions).T

        sat_norm = sat_pos / np.linalg.norm(sat_pos, axis=1)[:, np.newaxis]

        # ── Architecture & feeder-link resolution ─────────────────────────
        architecture = str(getattr(args, "architecture", "regenerative-isl"))
        dual_hop = bool(getattr(args, "dual_hop", False))
        use_dualhop = (
            architecture in ("bentpipe", "regenerative-isl")
            or bool(getattr(args, "dual_hop", False))
            or bool(getattr(args, "gateways", None))
        )
        n_sats = sat_norm.shape[0]
        gw_sees_sat = np.ones(n_sats, dtype=bool)
        gw_cart = None
        if use_dualhop:
            gw_pairs = []
            gw_arg = getattr(args, "gateways", None)
            if gw_arg:
                gw_pairs = [tuple(float(x) for x in g.split(',')) for g in gw_arg.split(';')]
            else:
                try:
                    from ..ground_stations import DEFAULT_GATEWAYS
                    for gw_obj in DEFAULT_GATEWAYS:
                        if gw_obj.enabled and 'vdes' in gw_obj.freq_bands:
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
                gw_sin_rho = (R_earth / r_sat) * gw_cos_elev
                gw_sin_rho = np.clip(gw_sin_rho, -1.0, 1.0)
                gw_rho = np.arcsin(gw_sin_rho)
                gw_lambda = np.pi / 2 - gw_min_elev_rad - gw_rho
                gw_min_cos = np.cos(gw_lambda)
                cos_angles = sat_norm @ gw_cart.T
                gw_sees_sat = np.any(cos_angles > gw_min_cos, axis=1)

        if t_idx == 0:
            n_gw = int(gw_sees_sat.sum()) if gw_cart is not None else 0
            if architecture == "bentpipe":
                print(f"   Architecture: BENT-PIPE — coverage requires sat visible from user AND gateway ({n_gw} gateway-reachable sats)")
            elif architecture == "store-forward":
                print(f"   Architecture: STORE-AND-FORWARD — all visible sats provide coverage (custody transfer)")
            else:
                print(f"   Architecture: REGENERATIVE-ISL — coverage via ISL mesh ({n_gw} gateway-reachable sats)")

        for i in range(0, len(grid_points), chunk_size):
            end = min(i + chunk_size, len(grid_points))
            chunk_obs = obs_vecs[i:end]

            cos_sim = np.dot(chunk_obs, sat_norm.T)
            max_cos = np.max(cos_sim, axis=1)

            # Geometric visibility gate
            visible_mask = max_cos > min_cos_angle

            # Slant range (km) and elevation angle to best satellite
            nadir_rad = np.arccos(np.clip(max_cos, -1.0, 1.0))
            dist_km = np.sqrt(
                r_sat**2 + R_earth**2 - 2.0 * r_sat * R_earth * np.cos(nadir_rad)
            )
            elev_deg = np.degrees(np.arcsin(np.clip(
                (r_sat * np.cos(nadir_rad) - R_earth) / dist_km, -1.0, 1.0
            )))

            # Full RF link budget — vectorized
            margin, raw_snr, _ = engine.link_budget(dist_km, elev_deg)
            # Shannon capacity of the SAME best-sat link availability is measured
            # on; only counted below when rf_mask says the budget closes.
            cap_mbps = None
            if capacity is not None:
                snr_lin = np.power(10.0, np.clip(raw_snr, -30.0, 60.0) / 10.0)
                cap_mbps = bw_hz * np.log2(1.0 + snr_lin) * 0.85 / 1e6

            # Architecture-aware RF coverage
            if architecture == "bentpipe":
                sat_has_feeder = gw_sees_sat
                usable = cos_sim[:, sat_has_feeder]
                if usable.shape[1] > 0:
                    feeder_visible = np.any(usable > min_cos_angle, axis=1)
                else:
                    feeder_visible = np.zeros(end - i, dtype=bool)
                rf_mask = feeder_visible & (margin > 0)
            elif architecture == "store-forward":
                rf_mask = visible_mask & (margin > 0)
                # --dual-hop: the link must ALSO close a feeder hop; without
                # this the flag was computed above and never read here.
                if dual_hop:
                    if gw_cart is None:
                        rf_mask = np.zeros(end - i, dtype=bool)      # no gateways
                    else:
                        usable = cos_sim[:, gw_sees_sat]
                        feeder = (np.any(usable > min_cos_angle, axis=1)
                                  if usable.shape[1] > 0
                                  else np.zeros(end - i, dtype=bool))
                        rf_mask = rf_mask & feeder
            else:  # regenerative-isl
                n_gw = int(gw_sees_sat.sum())
                if n_gw > 0 and n_sats > 1:
                    rf_mask = visible_mask & (margin > 0)
                else:
                    rf_mask = np.zeros(end - i, dtype=bool)
            coverage_counts[i:end] += rf_mask.astype(np.int32)
            if capacity is not None:
                # Only cells whose link budget closes contribute supply, so the
                # demand overlay stays consistent with availability_pct.
                for (clat, clon), cval in zip(grid_points[i:end],
                                              np.where(rf_mask, cap_mbps, 0.0)):
                    if cval > 0:
                        key = (t_idx, round(float(clat), 4), round(float(clon), 4))
                        capacity[key] += float(cval)

        if (t_idx + 1) % 10 == 0:
            print(f"  Processed {t_idx + 1}/{steps} timesteps...")

    availability_pct_flat = (coverage_counts / steps) * 100.0
    coverage_grid = availability_pct_flat.reshape(lat_grid.shape)

    # ── CSV output ─────────────────────────────────────────────────────────
    csv_filename = f"heatmap_rf_{args.comms}_{walker_suffix}.csv"
    with open(csv_filename, 'w', newline='') as csvfile:
        writer = csv.DictWriter(
            csvfile,
            fieldnames=['latitude', 'longitude', 'availability_pct', 'rf_availability_pct', 'wkt_geom'],
        )
        writer.writeheader()
        for (lat, lon), avail in zip(grid_points, availability_pct_flat):
            writer.writerow({
                'latitude':             f"{lat:.2f}",
                'longitude':            f"{lon:.2f}",
                'availability_pct':     f"{avail:.1f}",   # HeatmapViewer key
                'rf_availability_pct':  f"{avail:.1f}",   # descriptive alias
                'wkt_geom':             f"POINT({lon} {lat})",
            })

    print(f"💾 Saved: {csv_filename} (with WKT geometry for QGIS)")

    if demand_model is not None:
        demand_csv = f"demand_rf_{args.comms}_{walker_suffix}.csv"
        summary = write_demand_report(
            demand_model, capacity, float(getattr(args, "res", 5.0)), steps,
            grid_points, demand_csv,
        )
        with open(f"demand_rf_{args.comms}_{walker_suffix}.json", "w") as jf:
            _json.dump(summary, jf, indent=2)
        print(f"\u2705 Demand overlay → {demand_csv}")
        print(f"   Demand {summary['total_demand_mbps']} Mbps, supplied "
              f"{summary['total_supplied_mbps']} Mbps, satisfaction "
              f"{summary['coverage_satisfaction_pct']}%")

    # ── Image output ────────────────────────────────────────────────────────
    img_filename = f"heatmap_rf_{args.comms}_{walker_suffix}.png"
    title = (
        f"RF Link Budget Heatmap | {COMMS_PAYLOADS[args.comms]['desc']} | "
        f"{walker_suffix} | weather: {args.weather}"
    )
    save_heatmap_plot(lat_grid, lon_grid, coverage_grid, img_filename, title,
                      COMMS_PAYLOADS[args.comms]['desc'])