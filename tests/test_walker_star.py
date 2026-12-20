"""
Walker-Star vs Walker-Delta geometry.

Near-polar shells (Iridium NEXT 86.4 deg, OneWeb 87.9 deg) are Walker-STAR
constellations: their planes are spread over 180 deg of RAAN, because at
i ~ 90 deg a plane at RAAN+180 IS the same plane. Before this change the
generator only had Walker-Delta (360 deg), so every polar preset had mirrored
plane pairs and a seam placed where there should be a plane -- wrong coverage
near the poles and wrong constellation geometry overall.
"""

import re
from pathlib import Path

import pytest

from sim.constellation import (
    generate_multi_shell_tles,
    generate_walker_delta_tles,
    generate_walker_star_tles,
    generate_walker_tles,
)
from sim.constants import CONSTELLATION_PRESETS, KNOWN_CONSTELLATIONS


def _raans(tles):
    out = []
    for _name, _l1, l2 in tles:
        m = re.match(r"2 \d+ .*?\s([\d.]+)\s[\d.]+\s[\d.]+\s[\d.]+\s[\d.]+$", l2)
        # field 3 is inclination, field 4 is RAAN
        parts = l2.split()
        out.append(float(parts[3]))
    return sorted(out)


def test_delta_spans_360_and_star_spans_180():
    # one RAAN per plane (4 sats share each)
    delta = sorted({round(r, 3) for r in _raans(generate_walker_delta_tles(24, 6, 86.4, 780))})
    star = sorted({round(r, 3) for r in _raans(generate_walker_star_tles(24, 6, 86.4, 780))})

    # 6 planes -> delta spacing 60 deg (last at 300), star spacing 30 deg (last at 150)
    assert delta == pytest.approx([0, 60, 120, 180, 240, 300], abs=1e-3)
    assert star == pytest.approx([0, 30, 60, 90, 120, 150], abs=1e-3)


def test_same_satellite_count_and_planes():
    a = generate_walker_delta_tles(66, 6, 86.4, 780, 1)
    b = generate_walker_star_tles(66, 6, 86.4, 780, 1)
    assert len(a) == len(b) == 66
    assert len({round(r, 3) for r in _raans(a)}) == 6
    assert len({round(r, 3) for r in _raans(b)}) == 6


def test_dispatcher_defaults_to_delta_and_honours_star():
    d = generate_walker_tles(12, 3, 53.0, 600, pattern=None)
    d2 = generate_walker_tles(12, 3, 53.0, 600, pattern="delta")
    s = generate_walker_tles(12, 3, 53.0, 600, pattern="star")
    assert d == d2
    assert d != s
    # star must not reach 180 deg of RAAN span for 3 planes
    assert max(_raans(s)) == pytest.approx(120.0, abs=1e-3)


def test_multi_shell_honours_shell_pattern():
    shells = [
        {"sats": 24, "planes": 4, "inclination": 86.4, "altitude_km": 780,
         "phasing": 1, "name": "star shell", "pattern": "star"},
        {"sats": 24, "planes": 4, "inclination": 53.0, "altitude_km": 550,
         "phasing": 1, "name": "delta shell"},
    ]
    tles, shell_map, _meta = generate_multi_shell_tles(shells)
    assert len(tles) == 48

    star_raans = _raans([t for t in tles if shell_map[t[0]] == 0])
    delta_raans = _raans([t for t in tles if shell_map[t[0]] == 1])
    assert max(star_raans) == pytest.approx(135.0, abs=1e-3)   # 180 - 180/4
    assert max(delta_raans) == pytest.approx(270.0, abs=1e-3)  # 360 - 360/4


def test_near_polar_presets_are_marked_star():
    for name in ("iridium_next", "oneweb_phase1"):
        shells = KNOWN_CONSTELLATIONS[name]
        assert all(s.get("pattern") == "star" for s in shells), (
            f"{name} shells must carry pattern='star'; got "
            f"{[s.get('pattern') for s in shells]}"
        )

    for preset_name in ("Iridium NEXT", "OneWeb Phase 1"):
        assert CONSTELLATION_PRESETS[preset_name].get("pattern") == "star"


def test_sso_presets_stay_delta():
    """SSO shells (~97-98 deg) are NOT Walker-Star: at i != 90, RAAN and
    RAAN+180 are genuinely different planes."""
    for name, shells in KNOWN_CONSTELLATIONS.items():
        for s in shells:
            if 90.0 < s["inclination"] < 180.0:
                assert s.get("pattern", "delta") == "delta", (
                    f"{name} shell at {s['inclination']} deg should stay delta"
                )


def test_cli_accepts_pattern_flag_on_every_parser():
    """--pattern must be accepted by the same 11 parsers that take --sats."""
    src = Path(__file__).resolve().parents[1].joinpath("satsim_radio.py").read_text()
    assert "add_argument('--pattern'" in src
    # every parser variable that has --sats must be in the pattern loop
    m = re.search(r"for _wp in \(([^)]*)\):", src, re.S)
    assert m, "pattern loop not found"
    loop_vars = {v.strip() for v in m.group(1).split(",") if v.strip()}
    sats_vars = set(re.findall(r"(\w+_parser)\.add_argument\('--sats'", src))
    assert sats_vars <= loop_vars, f"parsers with --sats missing --pattern: {sats_vars - loop_vars}"
