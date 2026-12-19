"""
Demand overlay for CLI modes (throughput).

Per grid cell and time step: supplied capacity = sum of ip_throughput_mbps of
all links with positive margin to that cell; demand = terminals/km2 * cell area
* Mbps per terminal (sim.demand profiles). Allocation is LOCAL: each cell can
only use the capacity of links that see it (no pooling across cells, no beam
sharing between cells), so the numbers are an optimistic per-cell bound on
supply, not a network-level allocation.

Outputs per cell (time-averaged): demand_mbps, supplied_mbps,
unmet_demand_mbps, coverage_satisfaction_pct.
"""

import csv
import json as _json
import math
from collections import defaultdict

from .demand import DEMAND_PROFILES, DemandModel

R_EARTH_KM = 6378.137


def cell_area_km2(lat_deg: float, res_deg: float) -> float:
    """Area of a res x res degree cell centred on lat_deg (spherical Earth)."""
    d = math.radians(res_deg)
    lo = math.radians(max(-90.0, lat_deg - res_deg / 2))
    hi = math.radians(min(90.0, lat_deg + res_deg / 2))
    return R_EARTH_KM ** 2 * d * (math.sin(hi) - math.sin(lo))


def build_demand_model(args) -> DemandModel | None:
    """Create a DemandModel from --demand / --demand-config; None if not requested."""
    profile = getattr(args, 'demand', None)
    cfg_raw = getattr(args, 'demand_config', None)
    if not profile and not cfg_raw:
        return None
    cfg = {}
    if cfg_raw:
        cfg = _json.loads(cfg_raw)
    profile = profile or cfg.get('profile', 'rural')
    if profile not in DEMAND_PROFILES:
        raise ValueError(f"unknown demand profile '{profile}' (choose from {sorted(DEMAND_PROFILES)})")
    zones = [tuple(float(x) for x in z) for z in cfg.get('exclusion_zones', [])]
    return DemandModel(
        profile=profile,
        custom_terminals_per_km2=cfg.get('terminals_per_km2'),
        custom_bandwidth_per_terminal_mbps=cfg.get('bandwidth_per_terminal_mbps'),
        exclusion_zones=zones,
    )


def write_demand_report(model: DemandModel, capacity, res_deg: float, n_steps: int,
                        grid_points, out_csv: str) -> dict:
    """
    capacity: dict {(t_idx, lat, lon): supplied capacity in Mbps (closed links only)}
    grid_points: iterable of (lat, lon) cells that were simulated
    Returns a summary dict and writes out_csv.
    """
    per_cell = defaultdict(float)           # (lat, lon) -> sum over t of min(cap, demand)
    for (t_idx, lat, lon), cap in capacity.items():
        per_cell[(lat, lon)] += 0.0         # ensure key exists
    cells = sorted({(round(float(a), 4), round(float(b), 4)) for a, b in grid_points})

    cap_by_cell_t = defaultdict(dict)
    for (t_idx, lat, lon), cap in capacity.items():
        cap_by_cell_t[(lat, lon)][t_idx] = cap

    tot_dem = tot_sup = 0.0
    served_cells = 0
    with open(out_csv, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['lat', 'lon', 'demand_mbps', 'supplied_mbps',
                    'unmet_demand_mbps', 'coverage_satisfaction_pct', 'excluded'])
        for lat, lon in cells:
            dp = model.demand_at(lat, lon)
            demand = dp.terminals * dp.bandwidth_per_terminal_mbps * cell_area_km2(lat, res_deg)
            caps = cap_by_cell_t.get((lat, lon), {})
            supplied = sum(min(caps.get(t, 0.0), demand) for t in range(n_steps)) / max(n_steps, 1)
            unmet = max(demand - supplied, 0.0)
            sat = 100.0 if demand <= 0 else 100.0 * supplied / demand
            w.writerow([lat, lon, round(demand, 3), round(supplied, 4),
                        round(unmet, 3), round(sat, 2), int(dp.exclusion)])
            tot_dem += demand
            tot_sup += supplied
            if demand > 0 and supplied > 0:
                served_cells += 1
    return {
        'profile': model.profile_name,
        'cells': len(cells),
        'cells_with_any_supply': served_cells,
        'total_demand_mbps': round(tot_dem, 2),
        'total_supplied_mbps': round(tot_sup, 4),
        'total_unmet_mbps': round(tot_dem - tot_sup, 2),
        'coverage_satisfaction_pct': round(100.0 * tot_sup / tot_dem, 4) if tot_dem > 0 else 100.0,
    }
