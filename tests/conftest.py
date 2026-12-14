"""
Shared pytest fixtures for the 404-debug test suite.
"""
import pytest

from debug404 import config as cfg


@pytest.fixture
def tmp_config_dir(tmp_path, monkeypatch):
    """
    Redirect all config I/O to a temporary directory for each test.
    Prevents tests from touching the real ~/.config/404-debug/config.json.
    """
    monkeypatch.setattr(cfg, "_config_dir", lambda: tmp_path)
    return tmp_path
