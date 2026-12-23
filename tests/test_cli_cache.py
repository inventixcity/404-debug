"""
End-to-end tests for reusing explanations across ``f404 run`` processes.

Every run is a separate Python process.  A small launcher replaces the
provider call with a stub that appends one line to a counter file per
request, so the tests can count real requests across processes.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

PY = f'"{sys.executable}"'

_LAUNCHER = r'''
import os
import sys
from types import SimpleNamespace

from debug404 import ai, cli
from debug404 import config as cfg

counter = os.environ["F404_TEST_COUNTER"]
failing = os.environ.get("F404_TEST_FAIL") == "1"


def fake_completion(**kwargs):
    with open(counter, "a", encoding="utf-8") as fh:
        fh.write("request\n")
    if failing:
        raise RuntimeError("provider unavailable")
    return SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content="Explained: define the name first."))])


ai.completion = fake_completion
cfg.save_config({"provider": "groq", "model": "groq/test", "api_key": "k", "mode": "concept"})
sys.argv = ["f404", *sys.argv[1:]]
cli.main()
'''


@pytest.fixture
def project(tmp_path: Path) -> Path:
    workdir = tmp_path / "project"
    workdir.mkdir()
    (tmp_path / "launcher.py").write_text(_LAUNCHER, encoding="utf-8")
    (tmp_path / "home").mkdir()
    return workdir


def _write_script(project: Path, message: str) -> None:
    (project / "script.py").write_text(
        f"import sys\nsys.stderr.write({message!r} + '\\n')\nsys.exit(3)\n",
        encoding="utf-8",
    )


def _f404(project: Path, *args: str, fail: bool = False) -> subprocess.CompletedProcess:
    root = project.parent
    env = dict(os.environ)
    for var in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME"):
        env[var] = str(root / "home")
    env["F404_TEST_COUNTER"] = str(root / "requests.txt")
    env["F404_TEST_FAIL"] = "1" if fail else "0"
    env["COLUMNS"] = "200"
    # Rich draws box characters; match the UTF-8 setup `python -m debug404` does on Windows.
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, str(root / "launcher.py"), "run", *args, f"{PY} script.py"],
        cwd=project,
        env=env,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


def _requests(project: Path) -> int:
    path = project.parent / "requests.txt"
    return len(path.read_text(encoding="utf-8").splitlines()) if path.exists() else 0


def _nodes(project: Path) -> list[dict]:
    data = json.loads((project / ".404debug" / "error_graph.json").read_text(encoding="utf-8"))
    return data["nodes"]


def test_identical_failures_make_one_request_and_two_occurrences(project):
    _write_script(project, "NameError: name 'x' is not defined")

    first = _f404(project)
    second = _f404(project)

    assert (first.returncode, second.returncode) == (3, 3), first.stdout + second.stdout
    assert _requests(project) == 1
    assert "Explained: define the name first." in first.stdout
    assert "Explained: define the name first." in second.stdout
    assert "reusing the saved explanation" in second.stdout
    nodes = _nodes(project)
    assert len(nodes) == 2
    assert all(n["ai_explained"] for n in nodes)


def test_changed_stderr_misses(project):
    _write_script(project, "NameError: name 'x' is not defined")
    _f404(project)
    _write_script(project, "NameError: name 'y' is not defined")
    _f404(project)

    assert _requests(project) == 2
    assert len(_nodes(project)) == 2


def test_changed_mode_misses(project):
    _write_script(project, "NameError: name 'x' is not defined")
    _f404(project, "--mode", "concept")
    _f404(project, "--mode", "guide")
    _f404(project, "--mode", "guide")

    assert _requests(project) == 2


def test_deep_mode_is_never_cached(project):
    _write_script(project, "NameError: name 'x' is not defined")
    _f404(project, "--deep")
    _f404(project, "--deep")

    assert _requests(project) == 2
    assert not (project / ".404debug" / "explanations.json").exists()


def test_provider_error_is_not_cached(project):
    _write_script(project, "NameError: name 'x' is not defined")

    failed = _f404(project, fail=True)
    assert failed.returncode == 1
    assert "AI call failed" in failed.stderr

    retried = _f404(project)
    assert retried.returncode == 3
    assert "reusing the saved explanation" not in retried.stdout
    assert _requests(project) == 2


def test_unreadable_cache_entry_permits_a_retry(project):
    _write_script(project, "NameError: name 'x' is not defined")
    _f404(project)
    (project / ".404debug" / "explanations.json").write_text("{broken", encoding="utf-8")

    retried = _f404(project)
    assert retried.returncode == 3
    assert _requests(project) == 2
    # The retry rewrote a usable cache, so a third run is served from it.
    _f404(project)
    assert _requests(project) == 2
