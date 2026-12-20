"""
Preset catalog guards (study 2026-12-20, phase B).

Two jobs:
1. Every preset is structurally sane (required keys, physical ranges) so a
   typo cannot reach the generator.
2. The presets added/corrected from the study keep the numbers it documents,
   including the Walker parameters (i: T/P/F) that contradicted older entries.
"""

import pytest

from sim.constants import CONSTELLATION_PRESETS, KNOWN_CONSTELLATIONS

REQUIRED = ("sats", "planes", "altitude", "inclination")


def test_every_single_shell_preset_is_sane():
    problems = []
    for name, p in CONSTELLATION_PRESETS.items():
        for k in REQUIRED:
            if k not in p:
                problems.append(f"{name}: missing {k}")
        if p["sats"] < 1 or p["planes"] < 1:
            problems.append(f"{name}: non-positive sats/planes")
        if not 160.0 <= p["altitude"] <= 42000.0:
            problems.append(f"{name}: altitude {p['altitude']} out of range")
        if not 0.0 <= p["inclination"] <= 180.0:
            problems.append(f"{name}: inclination {p['inclination']} out of range")
        if p["sats"] % p["planes"] != 0:
            problems.append(f"{name}: {p['sats']} sats not divisible by {p['planes']} planes")
    assert not problems, "\n".join(problems)


def test_every_multi_shell_preset_is_sane():
    problems = []
    for name, shells in KNOWN_CONSTELLATIONS.items():
        assert shells, f"{name}: empty shell list"
        for sh in shells:
            for k in ("sats", "planes", "inclination", "altitude_km"):
                if k not in sh:
                    problems.append(f"{name}: shell missing {k}")
            if sh.get("pattern") not in (None, "delta", "star"):
                problems.append(f"{name}: bad pattern {sh.get('pattern')}")
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("name,expected", [
    ("SES O3b mPOWER", dict(sats=13, planes=1, altitude=8062, inclination=0.0)),
    ("Globalstar HIBLEO-4", dict(sats=24, planes=8, altitude=1414, inclination=52.0)),
    ("Qianfan (observed 2026)", dict(sats=275, planes=11, altitude=1068, inclination=89.0)),
    ("Starlink 2026 (480 km rep.)", dict(sats=256, planes=16, altitude=480, inclination=53.0)),
    ("Starlink V3/DTC (345 km rep.)", dict(sats=256, planes=16, altitude=345, inclination=53.0)),
])
def test_study_presets_keep_documented_numbers(name, expected):
    p = CONSTELLATION_PRESETS.get(name)
    assert p is not None, f"missing preset {name}"
    for k, want in expected.items():
        assert p[k] == want, f"{name}.{k} = {p[k]}, expected {want}"


def test_qianfan_is_star_geometry():
    """The study calls Qianfan a near-polar Walker-Star shell."""
    assert CONSTELLATION_PRESETS["Qianfan (observed 2026)"].get("pattern") == "star"


def test_study_walker_parameters_correct_the_planes():
    """The study's Walker table says OneWeb Gen1 is 648/12/1 and Starlink's
    97.6 deg shell is 348/6/F -- the presets carried 18 and 58 planes."""
    assert KNOWN_CONSTELLATIONS["oneweb_phase1"][0]["planes"] == 12
    polar = [s for s in KNOWN_CONSTELLATIONS["starlink_gen1"] if s["inclination"] > 90][0]
    assert polar["planes"] == 6 and polar["sats"] == 348


def test_telesat_lightspeed_baseline_shells():
    shells = KNOWN_CONSTELLATIONS["telesat_lightspeed"]
    assert len(shells) == 2
    polar, inclined = shells
    assert (polar["sats"], polar["planes"]) == (78, 6)
    assert polar["inclination"] == pytest.approx(98.98)
    assert polar["altitude_km"] == 1015
    assert (inclined["sats"], inclined["planes"]) == (220, 20)
    assert inclined["inclination"] == pytest.approx(50.88)
    assert inclined["altitude_km"] == 1325
    # SSO-ish polar (98.98) is NOT Walker-Star (only 85-90 deg shells are)
    assert polar.get("pattern", "delta") == "delta"
