"""
End-to-end tests for ``f404 run --json``.

Each test starts the CLI as a real subprocess with an empty home and config
directory, so stdout and stderr are the actual streams a caller would read.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

PY = f'"{sys.executable}"'


@pytest.fixture
def project(tmp_path: Path) -> Path:
    workdir = tmp_path / "project"
    workdir.mkdir()
    return workdir


def _f404_json(project: Path, script: str, *extra: str) -> subprocess.CompletedProcess:
    """Run ``f404 run --json <python script.py>`` inside *project*."""
    (project / "script.py").write_text(script, encoding="utf-8")
    home = project.parent / "home"
    home.mkdir(exist_ok=True)
    env = dict(os.environ)
    for var in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME"):
        env[var] = str(home)
    return subprocess.run(
        [sys.executable, "-m", "debug404", "run", "--json", *extra, f"{PY} script.py"],
        cwd=project,
        env=env,
        capture_output=True,
        timeout=60,
    )


def _result(proc: subprocess.CompletedProcess) -> dict:
    data = json.loads(proc.stdout.decode("utf-8"))
    assert data["version"] == 1
    assert data["command"] == f"{PY} script.py"
    assert data["exit_code"] == proc.returncode
    return data


def test_success_reports_no_diagnostic(project):
    proc = _f404_json(project, "print('all good')\n")

    assert proc.returncode == 0, proc.stderr
    data = _result(proc)
    assert data["diagnostic"] is None
    assert b"all good" in proc.stderr
    # Nothing is configured or recorded.
    assert not (project / ".404debug").exists()


def test_failure_reports_the_parsed_location(project):
    proc = _f404_json(project, "x = 1\nraise ValueError('bad value')\n")

    assert proc.returncode == 1, proc.stderr
    diagnostic = _result(proc)["diagnostic"]
    assert diagnostic["error_type"] == "ValueError"
    assert diagnostic["language"] == "python"
    assert diagnostic["file"] == "script.py"
    assert diagnostic["line"] == 2
    assert "bad value" in diagnostic["summary"]
    assert diagnostic["fingerprint"]
    assert b"Traceback" in proc.stderr
    assert not (project / ".404debug").exists()


def test_failure_without_stderr_reports_null(project):
    proc = _f404_json(project, "import sys\nsys.exit(7)\n")

    assert proc.returncode == 7, proc.stderr
    assert _result(proc)["diagnostic"] is None


def test_child_output_on_both_streams_stays_off_stdout(project):
    script = (
        "import sys\n"
        "for i in range(2000):\n"
        "    print('out-line', i)\n"
        "    sys.stderr.write(f'err-line {i}\\n')\n"
        "sys.exit(9)\n"
    )
    proc = _f404_json(project, script)

    assert proc.returncode == 9, proc.stderr
    data = _result(proc)
    assert data["diagnostic"] is not None
    assert b"out-line 1999" in proc.stderr
    assert b"err-line 1999" in proc.stderr
    assert b"out-line" not in proc.stdout


@pytest.mark.parametrize("flag", [["--deep"], ["--mode", "guide"]])
def test_json_rejects_an_ai_mode(project, flag):
    proc = _f404_json(project, "print('never run')\n", *flag)

    assert proc.returncode == 2
    assert proc.stdout == b""
    assert b"never run" not in proc.stderr
