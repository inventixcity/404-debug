"""
Smoke test for the installed console script.

Runs the ``f404`` entry point the way a user would: from a directory outside
the checkout, with no API keys in the environment and an empty config home.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sysconfig
from pathlib import Path

from debug404 import __version__


def _installed_f404() -> str:
    """Locate the f404 script installed alongside the running interpreter."""
    scripts = sysconfig.get_path("scripts")
    found = shutil.which("f404", path=scripts) or shutil.which("f404")
    assert found, f"f404 is not installed (looked in {scripts} and on PATH)"
    return found


def _clean_env(home: Path) -> dict[str, str]:
    env = {
        k: v for k, v in os.environ.items()
        if not k.endswith("_API_KEY") and not k.startswith("PYTHON")
    }
    # Point every config location platformdirs may consult at an empty dir.
    for var in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME"):
        env[var] = str(home)
    # The banner uses box-drawing characters; a Windows pipe defaults to cp1252.
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def test_installed_f404_reports_version(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    workdir = tmp_path / "elsewhere"
    workdir.mkdir()

    proc = subprocess.run(
        [_installed_f404(), "--version"],
        cwd=workdir,
        env=_clean_env(home),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=120,
    )
    out = proc.stdout.decode("utf-8", errors="replace")
    err = proc.stderr.decode("utf-8", errors="replace")

    assert proc.returncode == 0, err
    assert f"v{__version__}" in out
    assert not (workdir / ".404debug").exists()
    assert list(home.iterdir()) == []
