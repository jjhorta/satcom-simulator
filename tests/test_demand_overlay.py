import math
from types import SimpleNamespace

from sim.demand_overlay import build_demand_model, cell_area_km2, write_demand_report


def test_cell_area_sums_to_sphere():
    res = 10.0
    total = sum(cell_area_km2(-90 + res / 2 + i * res, res) * (360 / res) for i in range(int(180 / res)))
    assert math.isclose(total, 4 * math.pi * 6378.137 ** 2, rel_tol=1e-6)


def test_no_demand_requested():
    assert build_demand_model(SimpleNamespace(demand=None, demand_config=None)) is None


def test_overlay_supply_capped_and_exclusion(tmp_path):
    m = build_demand_model(SimpleNamespace(
        demand='rural', demand_config='{"exclusion_zones": [[50, 50, 500]]}'))
    cap = {(0, 0.0, 0.0): 1e9, (0, 50.0, 50.0): 5.0}     # huge capacity; capacity in excluded cell
    out = tmp_path / "d.csv"
    s = write_demand_report(m, cap, 10.0, 1, [(0.0, 0.0), (50.0, 50.0), (-30.0, 0.0)], str(out))
    rows = [r.split(',') for r in out.read_text().splitlines()[1:]]
    by = {(float(r[0]), float(r[1])): r for r in rows}
    assert float(by[(0.0, 0.0)][5]) == 100.0 and float(by[(0.0, 0.0)][4]) == 0.0   # capped at demand
    assert by[(50.0, 50.0)][6].strip() == '1' and float(by[(50.0, 50.0)][2]) == 0.0
    assert float(by[(-30.0, 0.0)][3]) == 0.0 and float(by[(-30.0, 0.0)][4]) > 0
    assert 0.0 < s['coverage_satisfaction_pct'] < 100.0
