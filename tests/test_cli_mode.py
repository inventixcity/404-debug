"""
Command-level tests for how ``f404 run`` picks the explanation mode.

The run handler is replaced so each test sees exactly the mode that
``run_cmd`` resolved, without running anything.
"""
from __future__ import annotations

import pytest
from typer.testing import CliRunner

from debug404 import cli
from debug404 import config as cfg


@pytest.fixture
def captured(tmp_config_dir, monkeypatch):
    """Records each (command, mode, silent) passed to the run handler."""
    calls: list[tuple[str, str, bool]] = []

    def fake_do_run(command: str, mode: str, silent: bool) -> None:
        calls.append((command, mode, silent))

    monkeypatch.setattr(cli, "_do_run", fake_do_run)
    return calls


def _save_mode(mode: str) -> None:
    cfg.save_config({
        "provider": "groq",
        "model": "test-model",
        "api_key": "test-key",
        "mode": mode,
    })


def _invoke(*args: str):
    return CliRunner().invoke(cli.app, ["run", *args])


def test_omitted_mode_without_config_is_concept(captured):
    result = _invoke("make")
    assert result.exit_code == 0, result.output
    assert captured == [("make", "concept", False)]


def test_omitted_mode_uses_the_saved_default(captured):
    _save_mode("guide")
    result = _invoke("make")
    assert result.exit_code == 0, result.output
    assert captured == [("make", "guide", False)]


@pytest.mark.parametrize("flag", ["-m", "--mode"])
def test_explicit_concept_beats_saved_guide(captured, flag):
    _save_mode("guide")
    result = _invoke(flag, "concept", "make")
    assert result.exit_code == 0, result.output
    assert captured == [("make", "concept", False)]


def test_long_mode_option_selects_guide(captured):
    _save_mode("concept")
    result = _invoke("--mode", "guide", "make")
    assert result.exit_code == 0, result.output
    assert captured == [("make", "guide", False)]


def test_deep_flag_beats_saved_and_explicit_modes(captured):
    _save_mode("guide")
    assert _invoke("--deep", "make").exit_code == 0
    assert _invoke("--deep", "-m", "concept", "make").exit_code == 0
    assert [mode for _, mode, _ in captured] == ["deep", "deep"]


def test_invalid_mode_is_rejected(captured):
    _save_mode("guide")
    result = _invoke("--mode", "verbose", "make")
    assert result.exit_code == 1
    assert "Unknown mode 'verbose'" in result.output
    assert captured == []


def test_mode_flag_inside_the_command_is_not_ours(captured):
    # `-m` here belongs to python; the saved default must still apply.
    _save_mode("guide")
    result = _invoke("python", "-m", "pytest")
    assert result.exit_code == 0, result.output
    assert captured == [("python -m pytest", "guide", False)]


def test_options_after_the_command_are_passed_through(captured):
    result = _invoke("--silent", "gcc", "--mode", "x", "-d", "main.c")
    assert result.exit_code == 0, result.output
    assert captured == [("gcc --mode x -d main.c", "concept", True)]


def test_unknown_saved_mode_falls_back_to_concept(captured):
    _save_mode("verbose")
    result = _invoke("make")
    assert result.exit_code == 0, result.output
    assert captured == [("make", "concept", False)]
