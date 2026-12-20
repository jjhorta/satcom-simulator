"""
CARL (ai_copilot) must expose exactly the modes the API accepts.

Why this exists: CARL's tool schema is the only place the LLM learns which
modes exist, and it had drifted to 6 modes while the API accepted 11 — the
four modes added later (heatmap-time, animate, throughput, maritime) were
invisible to it, and the executor's whitelist silently dropped their
parameters even when the model guessed them.

Everything here is parsed as TEXT: no fastapi import, so the test runs on the
host as part of the repo-root suite.
"""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TOOLS = REPO / "web/backend/app/ai_copilot/tools.py"
EXECUTOR = REPO / "web/backend/app/ai_copilot/executor.py"
JOBS_ROUTES = REPO / "web/backend/app/api/jobs_routes.py"


def _api_modes() -> set[str]:
    """Modes the job API dispatches on (models are validated per mode)."""
    src = JOBS_ROUTES.read_text()
    block = src.split("_DISPATCH = {", 1)[1].split("}", 1)[0]
    return set(re.findall(r'"([\w-]+)":\s*\w+Request', block))


def _tool_modes() -> set[str]:
    """mode enum advertised to the LLM for submit_simulation."""
    src = TOOLS.read_text()
    after = src.split('name": "submit_simulation"', 1)[1]
    m = re.search(r'"enum":\s*\[([^\]]*)\]', after)
    assert m, "no mode enum found in submit_simulation"
    return set(re.findall(r'"([\w-]+)"', m.group(1)))


def _executor_modes() -> set[str]:
    """modes list returned by get_simulation_options."""
    src = EXECUTOR.read_text()
    m = re.search(r'"modes":\s*\[([^\]]*)\]', src)
    assert m, "no modes list in executor"
    return set(re.findall(r'"([\w-]+)"', m.group(1)))


def test_carl_tool_enum_matches_api_dispatch():
    api, tool = _api_modes(), _tool_modes()
    assert tool == api, (
        f"CARL advertises {sorted(tool)}\nAPI accepts {sorted(api)}\n"
        f"missing from CARL: {sorted(api - tool)}\nextra in CARL: {sorted(tool - api)}"
    )


def test_carl_options_report_matches_api_dispatch():
    api, reported = _api_modes(), _executor_modes()
    assert reported == api, (
        f"get_simulation_options reports {sorted(reported)}, API accepts {sorted(api)} "
        f"(missing: {sorted(api - reported)})"
    )


def test_carl_schema_exposes_new_features():
    """Parameters for the modes added after CARL was written must be in the schema."""
    src = TOOLS.read_text()
    block = src.split('name": "submit_simulation"', 1)[1].split('name": "submit_batch_sweep"', 1)[0]
    for param in ("demand", "demand_config", "vessels", "lanes", "speed_kn",
                  "architecture", "dual_hop", "gateways", "location", "route",
                  "shells", "constellation", "duration", "step", "sso"):
        assert f'"{param}"' in block, f"submit_simulation schema is missing '{param}'"


def test_carl_executor_forwards_all_arguments():
    """The executor used to whitelist base + latency keys and drop everything
    else (demand, vessels, lanes, dual_hop, shells ... ran on defaults)."""
    src = EXECUTOR.read_text()
    assert "payload.update({k: v for k, v in args.items()" in src, (
        "executor no longer forwards the model's arguments"
    )
    assert 'for key in ("from_location"' not in src, (
        "the old latency-only whitelist is back"
    )
