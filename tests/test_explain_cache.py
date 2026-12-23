"""Unit tests for the per-project explanation cache."""
from __future__ import annotations

import json

import pytest

from debug404 import explain_cache as ec


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _key(**overrides) -> str:
    args = {
        "fingerprint": "fp",
        "stderr": "NameError: name 'x' is not defined",
        "command": "python main.py",
        "mode": "concept",
        "provider": "groq",
        "model": "groq/llama",
    }
    args.update(overrides)
    return ec.make_key(**args)


def test_store_then_lookup_round_trips(project):
    ec.store(_key(), "use x before defining it")
    assert ec.lookup(_key()) == "use x before defining it"
    assert ec.cache_path().exists()


@pytest.mark.parametrize("field, value", [
    ("fingerprint", "other"),
    ("stderr", "NameError: name 'y' is not defined"),
    ("command", "python other.py"),
    ("mode", "guide"),
    ("provider", "openai"),
    ("model", "groq/other"),
])
def test_every_key_part_changes_the_key(field, value):
    assert _key(**{field: value}) != _key()


def test_missing_file_is_a_miss(project):
    assert ec.lookup(_key()) is None


@pytest.mark.parametrize("content", [
    "{not json",
    "[]",
    json.dumps({"version": 99, "entries": {}}),
    json.dumps({"version": 1, "entries": []}),
])
def test_unreadable_cache_is_a_miss_and_can_be_rewritten(project, content):
    path = ec.cache_path()
    path.parent.mkdir(parents=True)
    path.write_text(content, encoding="utf-8")

    assert ec.lookup(_key()) is None
    ec.store(_key(), "fresh")
    assert ec.lookup(_key()) == "fresh"


@pytest.mark.parametrize("entry", [None, "text", {"explanation": ""}, {"explanation": 3}])
def test_malformed_entry_is_a_miss(project, entry):
    path = ec.cache_path()
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps({"version": 1, "entries": {_key(): entry}}), encoding="utf-8"
    )
    assert ec.lookup(_key()) is None


def test_empty_explanation_is_not_stored(project):
    ec.store(_key(), "   ")
    assert not ec.cache_path().exists()


def test_cache_keeps_only_the_newest_entries(project, monkeypatch):
    monkeypatch.setattr(ec, "MAX_ENTRIES", 3)
    keys = [_key(command=f"cmd {i}") for i in range(5)]
    for i, key in enumerate(keys):
        ec.store(key, f"answer {i}")

    assert [ec.lookup(k) for k in keys] == [None, None, "answer 2", "answer 3", "answer 4"]
    data = json.loads(ec.cache_path().read_text(encoding="utf-8"))
    assert len(data["entries"]) == 3


def test_restoring_an_entry_makes_it_newest(project, monkeypatch):
    monkeypatch.setattr(ec, "MAX_ENTRIES", 2)
    a, b, c = (_key(command=c) for c in "abc")
    ec.store(a, "A")
    ec.store(b, "B")
    ec.store(a, "A again")
    ec.store(c, "C")
    assert ec.lookup(a) == "A again"
    assert ec.lookup(b) is None


def test_no_temporary_files_are_left_behind(project):
    ec.store(_key(), "x")
    assert [p.name for p in ec.cache_path().parent.iterdir()] == ["explanations.json"]


def test_deep_mode_is_not_cacheable():
    assert ec.is_cacheable("concept")
    assert ec.is_cacheable("guide")
    assert not ec.is_cacheable("deep")
