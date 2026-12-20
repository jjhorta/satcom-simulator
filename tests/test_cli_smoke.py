"""
Smoke tests: every CLI mode runs to completion and writes its output.

This is the regression net for the dispatch bug class — satsim_radio.py has
already shipped twice with a subparser that had no `elif args.mode == ...`
branch (heatmap-time, throughput), which made the mode silently do nothing and
exit 0. `test_cli_dispatch.py` covers the source-level check; these tests
actually execute each mode with tiny parameters and assert a non-empty file
appears, so a mode that "succeeds" without producing anything fails here too.

Runs the CLI in a subprocess with PYTHONPATH/VIRTUAL_ENV unset (B2: Hermes
exports a PYTHONPATH pointing at its own site-packages, which breaks the repo
venv's PIL import). Outputs go to a tmp dir so the repo stays clean.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PYTHON = REPO / "venv" / "bin" / "python3"
SCRIPT = REPO / "satsim_radio.py"

# mode -> (argv, glob of at least one file that must exist and be non-empty)
MODES = {
    "heatmap": (
        ["--sats", "4", "--planes", "2", "--res", "30"],
        "heatmap_*.csv",
    ),
    "heatmap-rf": (
        # --demand on by default here so the overlay path stays covered
        ["--sats", "4", "--planes", "2", "--res", "30", "--demand", "rural"],
        "heatmap_rf_*.csv",
    ),
    "heatmap-time": (
        ["--sats", "4", "--planes", "2", "--res", "30"],
        "revisit_*.csv",
    ),
    "sky": (
        ["--sats", "4", "--planes", "2", "--duration", "30", "--speed", "60", "--save"],
        "sky_*.gif",
    ),
    "orbit": (
        ["--sats", "4", "--planes", "2", "--duration", "1", "--save"],
        "orbit_*.gif",
    ),
    "track": (
        ["--sats", "4", "--planes", "2", "--duration", "1", "--save"],
        "track_*.png",
    ),
    "route": (
        ["--route", "titan_corridor", "--sats", "4", "--planes", "2",
         "--duration", "1", "--save"],
        "route_*.csv",
    ),
    "latency": (
        ["--sats", "4", "--planes", "2", "--duration", "5", "--step", "5"],
        "latency_*.csv",
    ),
    "throughput": (
        ["--sats", "4", "--planes", "2", "--duration", "10", "--step", "10",
         "--res", "30"],
        "throughput_*.csv",
    ),
    "maritime": (
        ["--sats", "4", "--planes", "2", "--duration", "30", "--step", "15",
         "--vessels", "3"],
        "maritime_*.csv",
    ),
    "animate": (
        ["--sats", "4", "--planes", "2", "--duration", "30", "--step", "15"],
        "animation_*.json",
    ),
}


def run_mode(mode: str, args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "VIRTUAL_ENV")}
    env["MPLBACKEND"] = "Agg"          # never open a display in CI
    return subprocess.run(
        [str(PYTHON), str(SCRIPT), mode, *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )


def test_every_subparser_is_dispatched():
    """Source-level guard: each subparser has a matching dispatch branch."""
    src = (REPO / "satsim_radio.py").read_text()
    parsers = set()
    dispatched = set()
    for line in src.splitlines():
        if "add_parser('" in line:
            parsers.add(line.split("add_parser('")[1].split("'")[0])
        if "args.mode == '" in line:
            dispatched.add(line.split("args.mode == '")[1].split("'")[0])
    assert parsers, "no subparsers found — parser structure changed?"
    missing = parsers - dispatched
    assert not missing, f"subparsers with no dispatch branch: {sorted(missing)}"
    assert not (dispatched - parsers), f"dispatch for unknown modes: {sorted(dispatched - parsers)}"


@pytest.mark.parametrize("mode", sorted(MODES))
def test_mode_runs_and_writes_output(mode, tmp_path):
    args, pattern = MODES[mode]
    proc = run_mode(mode, args, tmp_path)

    assert proc.returncode == 0, (
        f"{mode} exited {proc.returncode}\n"
        f"--- stdout ---\n{proc.stdout[-2000:]}\n"
        f"--- stderr ---\n{proc.stderr[-2000:]}"
    )

    matches = [p for p in tmp_path.glob(pattern) if p.is_file() and p.stat().st_size > 0]
    assert matches, (
        f"{mode} exited 0 but wrote no non-empty {pattern}\n"
        f"dir contents: {[p.name for p in tmp_path.iterdir()]}\n"
        f"--- stdout tail ---\n{proc.stdout[-1500:]}"
    )


def test_sky_save_with_sub_speed_duration(tmp_path):
    """Regression: duration < speed used to yield frames=0 -> IndexError in
    anim.save(), so `sky --save` crashed whenever duration < speed."""
    proc = run_mode("sky", ["--sats", "4", "--planes", "2",
                            "--duration", "30", "--speed", "60", "--save"], tmp_path)
    assert proc.returncode == 0, proc.stderr[-1500:]
    gifs = list(tmp_path.glob("sky_*.gif"))
    assert gifs and gifs[0].stat().st_size > 0, [p.name for p in tmp_path.iterdir()]




@pytest.mark.parametrize("mode", ["throughput", "heatmap-rf"])
def test_demand_overlay_writes_report(mode, tmp_path):
    """--demand must add demand_*.csv/json alongside the mode's own output."""
    base = list(MODES[mode][0])
    args = base + ["--demand", "rural"]
    proc = run_mode(mode, args, tmp_path)

    assert proc.returncode == 0, proc.stderr[-2000:]
    reports = [p for p in tmp_path.glob("demand_*.csv") if p.stat().st_size > 0]
    assert reports, f"{mode} wrote no demand_*.csv: {[p.name for p in tmp_path.iterdir()]}"
    assert list(tmp_path.glob("demand_*.json")), "demand summary JSON missing"

    header = reports[0].read_text().splitlines()[0]
    for col in ("demand_mbps", "supplied_mbps", "unmet_demand_mbps",
                "coverage_satisfaction_pct", "excluded"):
        assert col in header, f"missing column {col} in {header}"


@pytest.mark.parametrize("mode", ["throughput", "heatmap-rf"])
def test_demand_rejects_unknown_profile(mode, tmp_path):
    proc = run_mode(mode, MODES[mode][0] + ["--demand", "nope"], tmp_path)
    assert proc.returncode == 2, (
        f"expected exit 2 for a bad profile, got {proc.returncode}\n{proc.stderr[-800:]}"
    )
    assert not list(tmp_path.glob("demand_*.csv")), "wrote a report despite the error"




def test_plotly_backend_renders_interactive_html(tmp_path):
    """--backend plotly is the path the plotly==7.2.0 pin protects.

    Note the flag is TOP-LEVEL: `satsim_radio.py --backend plotly <mode>`,
    not `<mode> --backend plotly`.
    """
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "VIRTUAL_ENV")}
    env["MPLBACKEND"] = "Agg"
    proc = subprocess.run(
        [str(PYTHON), str(SCRIPT), "--backend", "plotly", "heatmap",
         "--sats", "4", "--planes", "2", "--res", "30"],
        cwd=str(tmp_path), env=env, capture_output=True, text=True, timeout=300,
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    html = [f for f in tmp_path.glob("*.html") if f.stat().st_size > 0]
    assert html, f"no interactive HTML: {[f.name for f in tmp_path.iterdir()]}"
    # a real plotly document, not an empty stub
    assert "plotly" in html[0].read_text(errors="ignore").lower()




def _heatmap_md5(tmp_path, name, extra):
    """Run heatmap in its own subdir and return the md5 of its CSV."""
    import hashlib
    d = tmp_path / name
    d.mkdir()
    proc = run_mode("heatmap", ["--sats", "4", "--planes", "2", "--res", "30", *extra], d)
    assert proc.returncode == 0, proc.stderr[-1500:]
    csvs = sorted(d.glob("heatmap_*.csv"))
    assert csvs, f"no csv in {name}: {[f.name for f in d.iterdir()]}"
    return hashlib.md5(csvs[0].read_bytes()).hexdigest()


def test_dual_hop_gates_store_forward_coverage(tmp_path):
    """--dual-hop used to be a silent no-op in the heatmap family.

    The gateway geometry was computed for every run, but only the bentpipe
    branch ever read it -- so toggling --dual-hop produced byte-identical
    output (verified on the deployed stack: same md5 with and without the
    flag). The flag's help text promises "user link AND feeder link must be
    available", so store-forward now gates coverage on it.
    """
    plain = _heatmap_md5(tmp_path, "storefwd", ["--architecture", "store-forward"])
    gated = _heatmap_md5(tmp_path, "storefwd_dual",
                         ["--architecture", "store-forward", "--dual-hop"])
    assert plain != gated, "--dual-hop still changes nothing for store-forward"

    # Under regenerative-isl the flag must stay inert: with an ISL mesh any
    # visible satellite can route to a gateway, so per-point feeder gating
    # would contradict the architecture. Defaults must not shift either.
    base = _heatmap_md5(tmp_path, "regen", [])
    dual = _heatmap_md5(tmp_path, "regen_dual", ["--dual-hop"])
    assert base == dual, "dual-hop altered the default (regenerative-isl) result"




def test_sky_multishell_save(tmp_path):
    """Multi-shell sky view used to crash with UnboundLocalError: `inc` was only
    assigned in the single-shell branch, but walker_suffix was built from it in
    both update() and the --save block. Reported from manual GUI testing with
    `sky --shells [...] --location tanger_med --save`.

    Multi-shell is covered only for sky here: it is the mode where the suffix
    convention (multi_<name>_<N>sats, as used by heatmap/heatmap-rf/
    heatmap-time/latency/orbit/route) was missing entirely.
    """
    shells = ('[{"sats": 18, "planes": 6, "inclination": 47, "altitude_km": 750, '
              '"phasing": 1, "name": "Orbcomm OG2"}]')
    proc = run_mode("sky", ["--shells", shells, "--location", "tanger_med",
                            "--comms", "5g", "--duration", "60", "--speed", "60",
                            "--max-sats", "250", "--save"], tmp_path)
    assert proc.returncode == 0, (
        f"multi-shell sky failed\n--- stdout ---\n{proc.stdout[-1500:]}\n"
        f"--- stderr ---\n{proc.stderr[-1500:]}"
    )
    gifs = [f for f in tmp_path.glob("sky_*.gif") if f.stat().st_size > 0]
    assert gifs, f"no gif: {[f.name for f in tmp_path.iterdir()]}"
    # filename must follow the multi-shell convention, not walker_<inc>_...
    assert "multi_" in gifs[0].name, gifs[0].name
    assert "UnboundLocalError" not in (proc.stdout + proc.stderr)




def _modes_accepting_shells() -> list[str]:
    """Modes whose parser declares --shells, read from the source.

    A naive split-by-add_parser scan is wrong here: heatmap-rf declares its
    arguments in two blocks with heatmap-time's parser in between, so its
    --shells lands in the wrong chunk. Track the parser VARIABLE instead.
    """
    import re
    src = (REPO / "satsim_radio.py").read_text()
    var_to_mode: dict[str, str] = {}
    shells_vars: set[str] = set()
    for line in src.splitlines():
        m = re.search(r"(\w+)\s*=\s*subparsers\.add_parser\('([\w-]+)'", line)
        if m:
            var_to_mode[m.group(1)] = m.group(2)
        m2 = re.search(r"(\w+)\.add_argument\('--shells'", line)
        if m2:
            shells_vars.add(m2.group(1))
    return sorted({var_to_mode[v] for v in shells_vars if v in var_to_mode})


# Multi-shell orbit goes through _view_orbit_multi_shell(), which writes an
# interactive HTML instead of the single-shell GIF -- both count as output.
MULTI_SHELL_PATTERNS = {"orbit": ["orbit_*.gif", "orbit_*.html"]}

_SHELLS_JSON = ('[{"sats": 6, "planes": 3, "inclination": 55, "altitude_km": 600, '
                '"phasing": 1, "name": "TestShell"}]')


@pytest.mark.parametrize("mode", _modes_accepting_shells())
def test_multishell_runs(mode, tmp_path):
    """Every mode that accepts --shells must actually run with one.

    Both multi-shell bugs found so far lived only on this path and slipped
    past the single-shell smoke tests: sky built walker_suffix from an
    unbound `inc`, and throughput passed a `name_prefix` keyword that
    generate_multi_shell_tles() never had (TypeError).
    """
    args = [*MODES[mode][0], "--shells", _SHELLS_JSON]
    pattern = MODES[mode][1]
    proc = run_mode(mode, args, tmp_path)

    assert proc.returncode == 0, (
        f"{mode} with --shells exited {proc.returncode}\n"
        f"--- stdout ---\n{proc.stdout[-2000:]}\n--- stderr ---\n{proc.stderr[-2000:]}"
    )
    patterns = MULTI_SHELL_PATTERNS.get(mode, [pattern])
    matches = [f for pat in patterns for f in tmp_path.glob(pat) if f.stat().st_size > 0]
    assert matches, (
        f"{mode} with --shells wrote no non-empty {'/'.join(patterns)}: "
        f"{[f.name for f in tmp_path.iterdir()]}"
    )


def test_unknown_mode_is_rejected(tmp_path):
    proc = run_mode("no-such-mode", [], tmp_path)
    assert proc.returncode == 2, f"expected argparse exit 2, got {proc.returncode}"
