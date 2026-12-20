"""
Shared test configuration.

Some tests in this directory exercise the web backend (`tests/test_db.py`)
and import `app.*`, which needs FastAPI. FastAPI is only installed inside the
api Docker image — there is no backend venv on the host — so collecting those
modules used to abort the ENTIRE run with `ModuleNotFoundError` instead of
skipping them. Skip them here when the dependency is absent so the CLI/sim
tests always run.
"""

import importlib.util

collect_ignore_glob: list[str] = []

if importlib.util.find_spec("fastapi") is None:
    collect_ignore_glob.append("test_db.py")
