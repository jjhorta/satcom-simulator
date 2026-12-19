import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # repo root (sim package)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from worker.tasks import _build_command


def test_list_params_become_csv_flags():
    cmd = _build_command(Path("py"), Path("script.py"), "maritime",
                         {"mode": "maritime", "lanes": ["titan_corridor", "silk_vein"],
                          "vessels": 6, "seed": 42})
    i = cmd.index("--lanes")
    assert cmd[i + 1] == "titan_corridor,silk_vein"


def test_booleans_none_and_scalars():
    cmd = _build_command(Path("py"), Path("script.py"), "sky", {"mode": "sky", "coverage": True,
                                                               "trails": False, "duration": None, "speed": 60})
    assert "--coverage" in cmd and "--trails" not in cmd and "--duration" not in cmd
    assert cmd[cmd.index("--speed") + 1] == "60"


def test_constellation_geometry_handled_once():
    cmd = _build_command(Path("py"), Path("script.py"), "orbit",
                         {"mode": "orbit", "sats": 66, "planes": 6, "altitude": 550.0})
    assert cmd.count("--sats") == 1 and cmd[cmd.index("--sats") + 1] == "66"
