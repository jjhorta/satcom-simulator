"""
API tests for /api/sim/*.

FastAPI and the app itself only exist inside the api image — there is no
backend venv on the host — so run them there:

    docker exec -e PYTHONDONTWRITEBYTECODE=1 web-api-1 \
        python3 -m pytest -p no:cacheprovider -q \
        /app/simulator/web/backend/tests/test_api_sim.py

On the host this module skips itself (pytest.importorskip) instead of
aborting collection, so the repo-root suite stays green.

Isolation: OUTPUTS_DIR is pointed at a scratch directory BEFORE app.main is
imported, because the startup handler reads the module-level Settings rather
than the dependency override. Nothing here touches real job data or the
production users.db.
"""

import os
import tempfile

import pytest

pytest.importorskip("fastapi", reason="backend deps live in the api docker image")

# Must be set before `app.main` is imported (it calls get_settings() at module
# level). Plain assignment, not setdefault: it has to beat a .env value too.
os.environ["OUTPUTS_DIR"] = tempfile.mkdtemp(prefix="sim_api_test_")

from fastapi.testclient import TestClient  # noqa: E402

from app.auth import get_current_user  # noqa: E402
from app.main import app  # noqa: E402

FAKE_USER = {
    "id": 4242,
    "email": "api-test@example.com",
    "username": "api-test",
    "role": "admin",
    "org_id": None,
}


@pytest.fixture()
def client():
    """Authenticated client (auth dependency stubbed out)."""
    app.dependency_overrides[get_current_user] = lambda: FAKE_USER
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def anon_client():
    """No auth override, so requests take the real 401 path."""
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


# ── Public endpoint ──────────────────────────────────────────────────────────

def test_demand_profiles_lists_builtin_profiles(client):
    r = client.get("/api/sim/demand-profiles")
    assert r.status_code == 200, r.text

    profiles = {p["id"]: p for p in r.json()["profiles"]}
    for name in ("rural", "urban", "maritime"):
        assert name in profiles, f"missing profile {name}: {sorted(profiles)}"
    assert profiles["rural"]["terminals_per_km2"] > 0
    assert profiles["rural"]["bandwidth_per_terminal_mbps"] > 0


# ── Auth ─────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("path", ["/api/sim/shapes", "/api/sim/ground-stations"])
def test_sim_routes_require_auth(anon_client, path):
    r = anon_client.get(path)
    assert r.status_code == 401, f"{path} answered {r.status_code} without a token"


# ── Demand engines ───────────────────────────────────────────────────────────

def test_demand_evaluates_rural_profile(client):
    r = client.post("/api/sim/demand", json={"lat": 38.7, "lon": -9.1, "profile": "rural"})
    assert r.status_code == 200, r.text

    body = r.json()
    assert body["profile"] == "rural"
    assert body["total_demand_mbps"] > 0, body
    # terminals x bandwidth must reproduce the total the endpoint reports
    assert body["total_demand_mbps"] == pytest.approx(
        body["terminals"] * body["bandwidth_per_terminal_mbps"], rel=1e-3
    )


def test_demand_evaluates_maritime_profile(client):
    """Maritime takes a different engine branch (MaritimeDemandModel)."""
    r = client.post("/api/sim/demand", json={"lat": 36.0, "lon": -8.0, "profile": "maritime"})
    assert r.status_code == 200, r.text
    assert r.json()["profile"] == "maritime"
    assert r.json()["total_demand_mbps"] > 0


def test_supply_demand_allocation_is_consistent(client):
    r = client.post("/api/sim/supply-demand", json={
        "profile": "rural", "grid_res": 30.0,
        "fairness": "proportional", "total_capacity_mbps": 1000.0,
    })
    assert r.status_code == 200, r.text

    body = r.json()
    assert body["points_served"] > 0
    assert body["total_supplied_mbps"] >= 0
    assert body["total_unmet_mbps"] >= 0
    assert 0.0 <= body["satisfaction_pct"] <= 100.0, body
    # supplied cannot exceed the capacity we handed in
    assert body["total_supplied_mbps"] <= 1000.0 + 1e-6, body


# ── Shapes persistence ───────────────────────────────────────────────────────

def test_shapes_roundtrip(client):
    empty = client.get("/api/sim/shapes")
    assert empty.status_code == 200
    assert empty.json() == {"type": "FeatureCollection", "features": []}

    geojson = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [-9.13, 38.72]},
            "properties": {"name": "test-point", "type": "point"},
        }],
    }
    saved = client.post("/api/sim/shapes", json={"geojson": geojson})
    assert saved.status_code == 200, saved.text
    assert saved.json() == {"status": "ok", "count": 1}

    back = client.get("/api/sim/shapes")
    assert back.status_code == 200
    assert len(back.json()["features"]) == 1
    assert back.json()["features"][0]["properties"]["name"] == "test-point"


# ── Ground stations ──────────────────────────────────────────────────────────

def test_ground_stations_lists_defaults(client):
    r = client.get("/api/sim/ground-stations")
    assert r.status_code == 200, r.text

    stations = r.json()
    assert isinstance(stations, list) and stations, "no default gateways returned"
    for gw in stations:
        assert -90.0 <= gw["latitude"] <= 90.0, gw
        assert -180.0 <= gw["longitude"] <= 180.0, gw


# ── Throughput ───────────────────────────────────────────────────────────────

def test_throughput_returns_numeric_results(client):
    """Tiny constellation + coarse grid so the nested loop stays fast."""
    r = client.post("/api/sim/throughput", json={
        "comms": "vdes", "sats": 4, "planes": 2,
        "grid_res": 30.0, "duration_min": 10, "step_min": 10,
    })
    assert r.status_code == 200, r.text

    body = r.json()
    assert body["total_links"] >= 0
    assert body["total_throughput_mbps"] >= 0
    assert body["mean_snr_db"] >= 0
    # NOTE: results_csv is declared but the endpoint never writes a file, so it
    # is always "". Asserting that would only pin the dead field in place — see
    # the note in the commit message instead.


# ── Options: walker pattern ──────────────────────────────────────────────────

def test_options_presets_expose_walker_pattern(client):
    """The form applies a preset's pattern when quick-filling, but the
    ConstellationPreset / ShellDef response models used to drop the field, so
    Iridium NEXT and OneWeb fell back to Walker-Delta without a word."""
    r = client.get("/api/options")
    assert r.status_code == 200, r.text
    body = r.json()

    presets = body["constellation_presets"]
    assert presets["Iridium NEXT"]["pattern"] == "star"
    assert presets["OneWeb Phase 1"]["pattern"] == "star"
    assert presets["Starlink 256 (Shell 1)"].get("pattern") in (None, "delta")

    groups = body["known_constellations"]
    assert groups["iridium_next"]["shells"][0]["pattern"] == "star"
    assert groups["starlink_gen1"]["shells"][0].get("pattern") in (None, "delta")


def test_options_presets_keep_default_comms(client):
    """default_comms / default_satellite_type live in the settings.json
    overrides, but the ConstellationPreset response model did not declare
    them, so pydantic dropped both and the form's "the preset suggests its
    payload" never fired."""
    from app.config import get_settings
    from app.settings_store import save_constellation_preset

    save_constellation_preset(get_settings().outputs_dir, "Lusospace-final", {
        "sats": 12, "planes": 4, "altitude": 600, "inclination": 97.6,
        "phasing": 1, "sso": False, "description": "test",
        "default_comms": "vdes", "default_satellite_type": "smallsat",
    })

    r = client.get("/api/options")
    assert r.status_code == 200, r.text
    p = r.json()["constellation_presets"]["Lusospace-final"]
    assert p["default_comms"] == "vdes"
    assert p["default_satellite_type"] == "smallsat"


# ── CARL chat export ─────────────────────────────────────────────────────────

def _seed_chat(user_id, name="Export me"):
    from app.config import get_settings
    from app.ai_copilot.chat_store import add_messages, create_chat
    out = get_settings().outputs_dir
    chat = create_chat(out, user_id, name)
    add_messages(out, chat["id"], user_id, [
        {"role": "user", "content": "hello CARL"},
        {"role": "assistant", "content": "hello engineer",
         "tools": [{"name": "submit_simulation", "arguments": "{}"}]},
    ])
    return chat["id"]


def test_carl_export_markdown_and_pdf(client):
    cid = _seed_chat(FAKE_USER["id"])

    md = client.get(f"/api/carl/chats/{cid}/export?format=md")
    assert md.status_code == 200, md.text
    assert md.headers["content-type"].startswith("text/markdown")
    assert 'filename="carl-export-me-' in md.headers["content-disposition"]
    assert "hello CARL" in md.text and "hello engineer" in md.text and "ConstellaSim" in md.text

    pdf = client.get(f"/api/carl/chats/{cid}/export?format=pdf")
    assert pdf.status_code == 200, pdf.text
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content[:5] == b"%PDF-" and len(pdf.content) > 2000


def test_carl_export_is_owner_only_and_validates_format(client):
    other = _seed_chat(user_id=999001, name="Somebody else")
    assert client.get(f"/api/carl/chats/{other}/export?format=md").status_code == 404
    assert client.get("/api/carl/chats/does-not-exist/export").status_code == 404

    mine = _seed_chat(FAKE_USER["id"])
    assert client.get(f"/api/carl/chats/{mine}/export?format=docx").status_code == 400


def test_carl_export_requires_auth(anon_client):
    assert anon_client.get("/api/carl/chats/x/export").status_code == 401
