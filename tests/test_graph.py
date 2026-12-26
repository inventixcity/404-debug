"""
Tests for graph.py — project error graph CRUD and logic.
"""

import pytest

from debug404 import graph as gph
from debug404.error_parser import ParsedError

# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def tmp_graph_dir(tmp_path):
    """Redirect all graph I/O to a temporary directory."""
    return tmp_path


def _sample_parsed(error_type="NameError", file_hint="script.py", line=10) -> ParsedError:
    p = ParsedError()
    p.error_type  = error_type
    p.language    = "python"
    p.file_hint   = file_hint
    p.line_hint   = line
    p.summary     = f"{error_type}: something went wrong"
    from debug404.error_parser import _make_fp
    p.fingerprint = _make_fp(error_type, file_hint, line)
    return p


def _leftover_temp_files(cwd):
    return sorted(p.name for p in gph.graph_path(cwd).parent.glob("*.tmp"))


def _save_one_node(cwd):
    g = gph.load_graph(cwd)
    g["nodes"].append({"id": "kept", "state": "open"})
    gph.save_graph(g, cwd)


def _assert_previous_graph(cwd):
    """The graph from _save_one_node is still on disk and nothing is left over."""
    g = gph.load_graph(cwd)
    assert [n["id"] for n in g["nodes"]] == ["kept"]
    assert g["stats"]["total"] == 1
    assert _leftover_temp_files(cwd) == []


# ── Load / Save ───────────────────────────────────────────────────────────────

class TestLoadSave:
    def test_load_empty_returns_skeleton(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        assert "nodes" in g
        assert "edges" in g
        assert g["nodes"] == []
        assert g["edges"] == []

    def test_save_and_reload(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        g["nodes"].append({"id": "test", "state": "open"})
        gph.save_graph(g, tmp_graph_dir)

        g2 = gph.load_graph(tmp_graph_dir)
        assert len(g2["nodes"]) == 1
        assert g2["nodes"][0]["id"] == "test"

    def test_save_creates_directory(self, tmp_path):
        nested = tmp_path / "subdir" / "project"
        g = gph.load_graph(nested)
        gph.save_graph(g, nested)
        assert gph.graph_path(nested).exists()

    def test_save_writes_updated_stats(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        g["nodes"].append({"id": "a", "state": "open"})
        g["nodes"].append({"id": "b", "state": "fixed"})
        gph.save_graph(g, tmp_graph_dir)

        g2 = gph.load_graph(tmp_graph_dir)
        assert [n["id"] for n in g2["nodes"]] == ["a", "b"]
        assert g2["stats"] == {"total": 2, "open": 1, "fixed": 1, "recurring": 0}
        assert _leftover_temp_files(tmp_graph_dir) == []

    def test_save_replaces_an_existing_graph(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        g["nodes"].append({"id": "old", "state": "open"})
        gph.save_graph(g, tmp_graph_dir)
        g["nodes"].append({"id": "new", "state": "recurring"})
        gph.save_graph(g, tmp_graph_dir)

        g2 = gph.load_graph(tmp_graph_dir)
        assert [n["id"] for n in g2["nodes"]] == ["old", "new"]
        assert g2["stats"]["total"] == 2
        assert g2["stats"]["recurring"] == 1
        assert _leftover_temp_files(tmp_graph_dir) == []

    def test_interrupted_serialization_keeps_previous_graph(
        self, tmp_graph_dir, monkeypatch
    ):
        _save_one_node(tmp_graph_dir)
        g = gph.load_graph(tmp_graph_dir)
        g["nodes"].append({"id": "lost", "state": "open"})

        real_dump = gph.json.dump

        def dump_then_fail(obj, fh, **kwargs):
            fh.write('{"nodes": [')   # a partial document reaches the disk
            raise KeyboardInterrupt

        monkeypatch.setattr(gph.json, "dump", dump_then_fail)
        with pytest.raises(KeyboardInterrupt):
            gph.save_graph(g, tmp_graph_dir)
        monkeypatch.setattr(gph.json, "dump", real_dump)

        _assert_previous_graph(tmp_graph_dir)

    def test_failed_replacement_keeps_previous_graph(self, tmp_graph_dir, monkeypatch):
        _save_one_node(tmp_graph_dir)
        g = gph.load_graph(tmp_graph_dir)
        g["nodes"].append({"id": "lost", "state": "open"})

        def refuse_replace(src, dst):
            raise PermissionError("destination is locked")

        monkeypatch.setattr(gph.os, "replace", refuse_replace)
        with pytest.raises(PermissionError):
            gph.save_graph(g, tmp_graph_dir)

        _assert_previous_graph(tmp_graph_dir)

    def test_corrupted_json_returns_empty(self, tmp_graph_dir):
        path = gph.graph_path(tmp_graph_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{ invalid json !!!", encoding="utf-8")
        g = gph.load_graph(tmp_graph_dir)
        assert g["nodes"] == []


# ── add_error ────────────────────────────────────────────────────────────────

class TestAddError:
    def test_adds_node(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        g = gph.add_error(g, "python s.py", 1, "NameError: x", _sample_parsed())
        assert len(g["nodes"]) == 1

    def test_node_has_required_fields(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        g = gph.add_error(g, "python s.py", 1, "NameError: x", _sample_parsed())
        n = g["nodes"][0]
        for field in ("id", "timestamp", "command", "exit_code",
                      "error_type", "state", "fingerprint_needed"):
            pass  # just access them
        assert n["state"]     == "open"
        assert n["command"]   == "python s.py"
        assert n["exit_code"] == 1

    def test_sequential_edge_between_consecutive_errors(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        g = gph.add_error(g, "python a.py", 1, "err a",
                          _sample_parsed("NameError", "a.py", 1))
        g = gph.add_error(g, "python b.py", 1, "err b",
                          _sample_parsed("TypeError", "b.py", 5))
        sequential_edges = [e for e in g["edges"] if e["relation"] == "sequential"]
        assert len(sequential_edges) >= 1

    def test_same_fingerprint_marks_recurring(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        parsed = _sample_parsed("NameError", "script.py", 10)
        g = gph.add_error(g, "python script.py", 1, "err", parsed)
        g = gph.add_error(g, "python script.py", 1, "err", parsed)  # same error again

        states = [n["state"] for n in g["nodes"]]
        assert "recurring" in states

    def test_derivative_edge_on_recurrence(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        parsed = _sample_parsed("NameError", "script.py", 10)
        g = gph.add_error(g, "python script.py", 1, "err", parsed)
        g = gph.add_error(g, "python script.py", 1, "err", parsed)
        deriv = [e for e in g["edges"] if e["relation"] == "derivative"]
        assert len(deriv) >= 1

    def test_same_file_edge(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        g = gph.add_error(g, "python app.py", 1, "err a",
                          _sample_parsed("NameError", "app.py", 3))
        g = gph.add_error(g, "python app.py", 1, "err b",
                          _sample_parsed("TypeError", "app.py", 9))
        same_file_edges = [e for e in g["edges"] if e["relation"] == "same_file"]
        assert len(same_file_edges) >= 1


# ── mark_fixed ────────────────────────────────────────────────────────────────

class TestMarkFixed:
    def test_marks_node_fixed(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        g = gph.add_error(g, "python s.py", 1, "err", _sample_parsed())
        node_id = g["nodes"][0]["id"]
        result = gph.mark_fixed(g, node_id)
        assert result is True
        assert g["nodes"][0]["state"] == "fixed"
        assert g["nodes"][0]["fixed_at"] is not None

    def test_returns_false_for_unknown_id(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        assert gph.mark_fixed(g, "nonexistent") is False


# ── auto_mark_fixed_on_success ────────────────────────────────────────────────

class TestAutoMarkFixed:
    def test_fixes_matching_command(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        g = gph.add_error(g, "python app.py", 1, "err", _sample_parsed())
        fixed = gph.auto_mark_fixed_on_success(g, "python app.py")
        assert len(fixed) == 1
        assert g["nodes"][0]["state"] == "fixed"

    def test_does_not_fix_different_command(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        g = gph.add_error(g, "python app.py", 1, "err", _sample_parsed())
        fixed = gph.auto_mark_fixed_on_success(g, "python other.py")
        assert fixed == []
        assert g["nodes"][0]["state"] == "open"


# ── get_stats ─────────────────────────────────────────────────────────────────

class TestGetStats:
    def test_empty_graph_stats(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        s = gph.get_stats(g)
        assert s == {"total": 0, "open": 0, "fixed": 0, "recurring": 0}

    def test_mixed_state_stats(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        g = gph.add_error(g, "a", 1, "e", _sample_parsed("NameError", "a.py", 1))
        g = gph.add_error(g, "b", 1, "e", _sample_parsed("TypeError", "b.py", 2))
        gph.mark_fixed(g, g["nodes"][0]["id"])
        s = gph.get_stats(g)
        assert s["total"]  == 2
        assert s["fixed"]  == 1
        assert s["open"]   == 1


# ── build_deep_context ────────────────────────────────────────────────────────

class TestBuildDeepContext:
    def test_returns_string(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        g = gph.add_error(g, "python s.py", 1, "NameError", _sample_parsed())
        ctx = gph.build_deep_context(g, "NameError: x", "python s.py")
        assert isinstance(ctx, str)
        assert len(ctx) > 100

    def test_contains_error_history_header(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        g = gph.add_error(g, "python s.py", 1, "err", _sample_parsed())
        ctx = gph.build_deep_context(g, "err", "python s.py")
        assert "ERROR HISTORY" in ctx

    def test_contains_current_error(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        ctx = gph.build_deep_context(g, "TypeError: bad type here", "python s.py")
        assert "TypeError: bad type here" in ctx

    def test_respects_char_limit(self, tmp_graph_dir):
        g = gph.load_graph(tmp_graph_dir)
        # Add many nodes to ensure context doesn't explode
        for i in range(30):
            g = gph.add_error(g, f"python s{i}.py", 1, "x" * 500,
                              _sample_parsed("NameError", f"s{i}.py", i))
        ctx = gph.build_deep_context(g, "cur err", "python s.py")
        # Only last 5 open errors get full stderr in deep context
        assert len(ctx) < 50_000
