"""
Command-level tests for ``f404 run`` before any configuration exists.

Each test points the config directory at an empty temporary directory and
runs a small Python child process through the real runner.
"""
from __future__ import annotations

import socket
import sys

import pytest
from typer.testing import CliRunner

from debug404 import ai, cli
from debug404 import config as cfg
from debug404 import graph as gph
from debug404.error_parser import parse_error

PY = f'"{sys.executable}"'


def _child(code: str) -> str:
    """A shell command that runs *code* with the current interpreter."""
    return f'{PY} -c "{code}"'


@pytest.fixture
def unconfigured(tmp_config_dir, tmp_path, monkeypatch):
    """An empty config directory, a scratch cwd and no way to reach an AI."""
    workdir = tmp_path / "project"
    workdir.mkdir()
    monkeypatch.chdir(workdir)

    def no_ai(**_kwargs):
        raise AssertionError("the AI must not be called")

    def no_network(*_args, **_kwargs):
        raise AssertionError("no network request may be made")

    monkeypatch.setattr(ai, "get_explanation", no_ai)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    assert not cfg.config_exists()
    return workdir


def _run(*args: str):
    return CliRunner().invoke(cli.app, ["run", *args])


def _text(result) -> str:
    """The output with Rich's line wrapping undone."""
    return " ".join(result.output.split())


def test_successful_command_runs_without_config(unconfigured):
    result = _run(_child("print('hello from child')"))

    assert result.exit_code == 0, result.output
    assert "hello from child" in result.output
    assert "No configuration found" not in result.output
    assert not cfg.config_exists()


@pytest.mark.parametrize("code", [3, 42])
def test_silent_returns_the_child_exit_code_without_config(unconfigured, code):
    result = _run(
        "--silent",
        _child(f"import sys; sys.stderr.write('boom'); sys.exit({code})"),
    )

    assert result.exit_code == code, result.output
    assert "No configuration found" not in result.output
    assert not cfg.config_exists()


def test_failing_run_without_config_explains_how_to_configure(unconfigured):
    result = _run(_child("import sys; sys.stderr.write('boom'); sys.exit(5)"))

    assert result.exit_code == 5, result.output
    assert "No configuration found" in _text(result)
    assert "f404 config init" in _text(result)
    assert not (unconfigured / ".404debug").exists()


def test_failing_run_without_stderr_needs_no_config(unconfigured):
    result = _run(_child("import sys; sys.exit(4)"))

    assert result.exit_code == 4, result.output
    assert "No stderr captured" in result.output
    assert "No configuration found" not in result.output


def test_success_still_marks_earlier_errors_fixed(unconfigured):
    command = _child("print('ok')")
    g = gph.load_graph()
    g = gph.add_error(
        graph=g,
        command=command,
        exit_code=1,
        stderr="boom",
        parsed=parse_error("boom", command),
        ai_explanation="earlier explanation",
        mode_used="concept",
    )
    gph.save_graph(g)

    result = _run(command)

    assert result.exit_code == 0, result.output
    assert "marked as fixed" in result.output
    nodes = gph.load_graph()["nodes"]
    assert [n["state"] for n in nodes] == ["fixed"]
