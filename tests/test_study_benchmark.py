"""
Analytic benchmark from the 2026-12-20 presets study (§ "Derived Orbital
Mechanics and Link Geometry Benchmark").

The study tabulates first-principles values (period, speed, max slant range,
Earth central half-angle, RTT, FSPL, peak Doppler, nodal precession) for 19
representative shells. Reproducing a handful of rows from closed form catches
regressions in the propagator constants and the link-budget geometry before
any figure is built on top of them.

Constants are the study's: WGS-84 equatorial radius 6378.137 km,
mu 398600.4418 km^3/s^2, c 299792.458 km/s, J2 1.08262668e-3.
"""

import math

R_E = 6378.137          # km
MU = 398600.4418        # km^3/s^2
C_KM_S = 299792.458     # km/s
C_M_S = 299792458.0     # m/s
J2 = 1.08262668e-3


def derive(h_km: float, inc_deg: float, elev_deg: float, f_ghz: float) -> dict:
    """Closed-form geometry + link values for a circular shell."""
    a = R_E + h_km
    period_min = 2 * math.pi * math.sqrt(a ** 3 / MU) / 60.0
    v_km_s = math.sqrt(MU / a)

    eps = math.radians(elev_deg)
    eta = math.asin((R_E / a) * math.cos(eps))       # nadir angle at the satellite
    lam = math.pi / 2 - eps - eta                    # Earth central half-angle
    d_max_km = R_E * math.sin(lam) / math.sin(eta)

    rtt0_ms = 2 * h_km / C_KM_S * 1000.0
    rtt_max_ms = 2 * d_max_km / C_KM_S * 1000.0

    f_hz = f_ghz * 1e9
    fspl = lambda d_km: 20 * math.log10(4 * math.pi * (d_km * 1000.0) * f_hz / C_M_S)

    # peak radial Doppler: full orbital speed times the projection factor
    # (R_E/a)cos(eps) -> occurs at the lowest visible elevation.
    # v is km/s -> must divide by c in km/s (mixing units gives 0.247 kHz)
    doppler_khz = v_km_s * (R_E / a) * math.cos(eps) * f_hz / C_KM_S / 1000.0

    n = math.sqrt(MU / a ** 3)                       # rad/s
    raan_rate_deg_day = (-1.5 * n * J2 * (R_E / a) ** 2
                         * math.cos(math.radians(inc_deg)) * 86400.0 * 180.0 / math.pi)

    return {
        "period_min": period_min,
        "v_km_s": v_km_s,
        "d_max_km": d_max_km,
        "lambda_deg": math.degrees(lam),
        "rtt0_ms": rtt0_ms,
        "rtt_max_ms": rtt_max_ms,
        "fspl0_db": fspl(h_km),
        "fspl_max_db": fspl(d_max_km),
        "doppler_khz": doppler_khz,
        "raan_rate_deg_day": raan_rate_deg_day,
    }


# Rows copied verbatim from the study table (h, inc, elev, f_ref) + expected values.
# Sentinel-1 is sun-synchronous: its precession is POSITIVE, the regression
# guard for the sign of the J2 term.
BENCHMARK = [
    ("Starlink Gen1 Shell 1 (550 km, 53 deg)", 550, 53.0, 25.0, 11.7,
     dict(period_min=95.65, v_km_s=7.585, d_max_km=1123.4, lambda_deg=8.45,
          rtt0_ms=3.67, rtt_max_ms=7.49, fspl0_db=168.6, fspl_max_db=174.8,
          doppler_khz=247.0, raan_rate_deg_day=-4.489)),
    ("Iridium NEXT (780 km, 86.4 deg)", 780, 86.4, 8.2, 1.621,
     dict(period_min=100.45, v_km_s=7.462, d_max_km=2464.6, lambda_deg=19.92,
          rtt0_ms=5.20, rtt_max_ms=16.44, fspl0_db=154.5, fspl_max_db=164.5,
          doppler_khz=35.6, raan_rate_deg_day=-0.418)),
    ("Eutelsat OneWeb Gen1 (1200 km, 87.9 deg)", 1200, 87.9, 25.0, 11.7,
     dict(period_min=109.42, v_km_s=7.252, d_max_km=2204.8, lambda_deg=15.29,
          rtt0_ms=8.01, rtt_max_ms=14.71, fspl0_db=175.4, fspl_max_db=180.7,
          doppler_khz=215.9, raan_rate_deg_day=-0.200)),
    ("GPS MEO (20180 km, 55 deg)", 20180, 55.0, 5.0, 1.57542,
     dict(period_min=717.89, v_km_s=3.874, d_max_km=25231.0, lambda_deg=71.16,
          rtt0_ms=134.63, rtt_max_ms=168.32, fspl0_db=182.5, fspl_max_db=184.4,
          doppler_khz=4.9, raan_rate_deg_day=-0.039)),
    ("Sentinel-1 SSO (693 km, 98.18 deg)", 693, 98.18, 5.0, 5.405,
     dict(period_min=98.63, v_km_s=7.508, d_max_km=2547.2, lambda_deg=21.03,
          rtt0_ms=4.62, rtt_max_ms=16.99, fspl0_db=163.9, fspl_max_db=175.2,
          doppler_khz=121.6, raan_rate_deg_day=0.988)),
]


def test_benchmark_rows_reproduce_from_closed_form():
    failures = []
    for name, h, inc, eps, f_ghz, expected in BENCHMARK:
        got = derive(h, inc, eps, f_ghz)
        for key, want in expected.items():
            # The table publishes 1-2 decimals (Doppler/RTT) or 3 decimals
            # (period/angular rates). Half a unit in the last published place
            # is the resolution limit, so do not demand more than that.
            tol = max(abs(want) * 0.005, 0.05)
            if abs(got[key] - want) > tol:
                failures.append(f"{name}: {key} got {got[key]:.4g} want {want} (tol {tol:.3g})")
    assert not failures, "\n".join(failures)


def test_physics_fspl_formula_matches_closed_form():
    """sim/physics.py uses 32.44 + 20log10(d_km) + 20log10(f_MHz); it must agree
    with 20log10(4*pi*d*f/c) to within the rounding of the 32.44 constant."""
    def sim_fspl(d_km, f_mhz):
        return 32.44 + 20 * math.log10(d_km) + 20 * math.log10(f_mhz)

    for h in (345, 550, 1200, 20180):
        for f_ghz in (1.575, 5.405, 11.7):
            closed = 20 * math.log10(4 * math.pi * (h * 1000.0) * (f_ghz * 1e9) / C_M_S)
            assert abs(sim_fspl(h, f_ghz * 1000.0) - closed) < 0.1, (h, f_ghz)
