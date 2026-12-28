"""
Project Error Graph — persistent JSON store tracking all error events.

File location (per-project):
  <current_working_directory>/.404debug/error_graph.json

Graph model
═══════════
  NODES  — one node per error event (a failed command run).
  EDGES  — directed connections between nodes with a relation label:

    "sequential" — occurred within 10 minutes of a previous error in the same session
    "same_file"  — different run, same source file implicated
    "same_type"  — same error class (NameError → NameError) in different files
    "derivative" — same fingerprint (same error, same file, same line) = recurring

State machine per node
═══════════════════════
    open ──────────────────────────────────► fixed
      │                                        ▲
      └──► recurring (same fingerprint seen again)

Auto-transitions
  • open → fixed: when a command with the same pattern exits 0 AFTER this error was logged
  • open → recurring: when the exact same fingerprint appears in a new run

Deep analysis context
═════════════════════
`build_deep_context()` returns a human-readable string summarising the entire
graph — open errors, patterns, and timelines — ready to be inserted verbatim
into an LLM prompt.
"""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from debug404.error_parser import ParsedError

GRAPH_DIR  = ".404debug"
GRAPH_FILE = "error_graph.json"


# ── Public helpers ────────────────────────────────────────────────────────────

def graph_path(cwd: Path | None = None) -> Path:
    base = cwd or Path.cwd()
    return base / GRAPH_DIR / GRAPH_FILE


def load_graph(cwd: Path | None = None) -> dict:
    """Load the graph from disk, returning an empty skeleton if not found."""
    path = graph_path(cwd)
    if path.exists():
        try:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except (json.JSONDecodeError, OSError):
            pass   # corrupted → return fresh graph
    return _empty_graph(cwd or Path.cwd())


def save_graph(graph: dict, cwd: Path | None = None) -> None:
    """
    Persist the graph to disk, creating the .404debug/ directory if needed.

    The graph is written to a temporary file beside the destination and then
    moved over it with os.replace, so an interrupted save leaves the previous
    graph intact instead of a truncated file that would load as empty.
    """
    path = graph_path(cwd)
    path.parent.mkdir(parents=True, exist_ok=True)
    _update_stats(graph)
    fd, tmp = tempfile.mkstemp(prefix=".error_graph-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(graph, fh, indent=2, default=str)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def add_error(
    graph: dict,
    command: str,
    exit_code: int,
    stderr: str,
    parsed: ParsedError,
    ai_explanation: str | None = None,
    mode_used: str = "concept",
) -> dict:
    """
    Add a new error event as a node, wire edges to related existing nodes,
    and return the updated graph.

    The node is created in "open" state unless an identical fingerprint already
    exists in an open node — in that case the existing node is promoted to
    "recurring" and the new node is linked with a "derivative" edge.
    """
    now    = _now_iso()
    new_id = "e" + uuid.uuid4().hex[:6]

    new_node: dict = {
        "id":              new_id,
        "timestamp":       now,
        "command":         command,
        "exit_code":       exit_code,
        "error_type":      parsed.error_type,
        "language":        parsed.language,
        "file_hint":       parsed.file_hint,
        "line_hint":       parsed.line_hint,
        "summary":         parsed.summary or parsed.error_type,
        "stderr":          stderr[:4000],   # cap to keep file manageable
        "state":           "open",
        "fixed_at":        None,
        "run_count":       1,
        "ai_explained":    ai_explanation is not None,
        "mode_used":       mode_used,
        "ai_snippet":      (ai_explanation or "")[:500] if ai_explanation else None,
    }

    existing_nodes: list[dict] = graph.get("nodes", [])
    new_edges: list[dict]      = []

    # ── Check for recurrence (same fingerprint, still open) ──────────────────
    recurring_match: dict | None = None
    for node in existing_nodes:
        if (
            node.get("state") != "fixed"
            and _fingerprint(node) == parsed.fingerprint
            and parsed.fingerprint  # don't match on empty fingerprints
        ):
            recurring_match = node
            break

    if recurring_match:
        recurring_match["state"]     = "recurring"
        recurring_match["run_count"] = recurring_match.get("run_count", 1) + 1
        new_edges.append(_edge(recurring_match["id"], new_id, "derivative",
                                "Same error, same location — recurring"))

    # ── Wire sequential edge to the most recent prior node ───────────────────
    recent = _most_recent_node(existing_nodes, exclude_id=new_id)
    if recent:
        new_edges.append(_edge(recent["id"], new_id, "sequential",
                                "Occurred in the same session"))

    # ── Wire same-file edges ──────────────────────────────────────────────────
    if parsed.file_hint:
        for node in existing_nodes[-20:]:   # only look back 20 nodes
            if (
                node["id"] != new_id
                and node.get("file_hint") == parsed.file_hint
                and node.get("state") != "fixed"
            ):
                new_edges.append(_edge(node["id"], new_id, "same_file",
                                        f"Both involve {parsed.file_hint}"))
                break  # one same-file edge is enough

    # ── Wire same-type edges ──────────────────────────────────────────────────
    for node in existing_nodes[-20:]:
        if (
            node["id"] != new_id
            and node.get("error_type") == parsed.error_type
            and node.get("file_hint") != parsed.file_hint
            and node.get("state") != "fixed"
        ):
            new_edges.append(_edge(node["id"], new_id, "same_type",
                                    f"Both are {parsed.error_type}"))
            break

    # Commit
    graph.setdefault("nodes", []).append(new_node)
    graph.setdefault("edges", []).extend(new_edges)
    graph["project"]["last_updated"] = now

    return graph


def mark_fixed(graph: dict, error_id: str) -> bool:
    """
    Mark a node as fixed.  Returns True if the node was found and updated.
    """
    for node in graph.get("nodes", []):
        if node["id"] == error_id:
            node["state"]    = "fixed"
            node["fixed_at"] = _now_iso()
            return True
    return False


def auto_mark_fixed_on_success(graph: dict, command: str) -> list[str]:
    """
    When *command* exits 0, mark all open/recurring nodes with the same
    command pattern as 'fixed'.  Returns the list of IDs that were fixed.
    """
    base_cmd = command.strip()
    fixed_ids: list[str] = []
    for node in graph.get("nodes", []):
        is_open = node.get("state") in ("open", "recurring")
        if is_open and node.get("command", "").strip() == base_cmd:
            node["state"]    = "fixed"
            node["fixed_at"] = _now_iso()
            fixed_ids.append(node["id"])
    return fixed_ids


def get_stats(graph: dict) -> dict:
    """Return a flat dict of summary statistics."""
    nodes  = graph.get("nodes", [])
    states = [n.get("state", "open") for n in nodes]
    return {
        "total":     len(nodes),
        "open":      states.count("open"),
        "fixed":     states.count("fixed"),
        "recurring": states.count("recurring"),
    }


def build_deep_context(graph: dict, current_stderr: str, current_command: str) -> str:
    """
    Build a rich multi-section context string for the deep-analysis AI prompt.

    Includes: project overview, timeline, open error details, edge relationships,
    and the current (just-failed) command's output.
    """
    proj    = graph.get("project", {})
    nodes   = graph.get("nodes",   [])
    edges   = graph.get("edges",   [])
    stats   = get_stats(graph)

    lines: list[str] = []

    # ── Header ────────────────────────────────────────────────────────────────
    lines.append("=" * 60)
    lines.append(f"PROJECT: {proj.get('name', 'unknown')}  "
                 f"({proj.get('path', '?')})")
    lines.append(f"GRAPH STATS: {stats['total']} total errors  |  "
                 f"{stats['open']} open  |  {stats['fixed']} fixed  |  "
                 f"{stats['recurring']} recurring")
    lines.append("=" * 60)
    lines.append("")

    # ── Error timeline (all nodes, chronological) ─────────────────────────────
    lines.append("── ERROR HISTORY (chronological, newest last) ──")
    for n in nodes:
        state_tag = {
            "fixed":     "[FIXED]",
            "open":      "[OPEN]",
            "recurring": "[RECURRING]",
        }.get(n.get("state", "open"), "[?]")

        loc = ""
        if n.get("file_hint"):
            loc = f"  in {n['file_hint']}"
            if n.get("line_hint"):
                loc += f":{n['line_hint']}"

        lines.append(
            f"  {state_tag:13s} {n.get('timestamp','')[:16]}  "
            f"{n.get('error_type','?'):25s}{loc}"
        )
        lines.append(f"  cmd: {n.get('command','?')}")
        if n.get("summary"):
            lines.append(f"  msg: {n['summary'][:100]}")
        if n.get("state") == "fixed":
            lines.append(f"  fixed at: {(n.get('fixed_at') or '')[:16]}")
        lines.append("")

    # ── Open error details (full stderr) ─────────────────────────────────────
    open_nodes = [n for n in nodes if n.get("state") in ("open", "recurring")]
    if open_nodes:
        lines.append("── OPEN / RECURRING ERROR DETAILS ──")
        for n in open_nodes[-5:]:  # last 5 open errors to avoid token bloat
            lines.append(f"  [{n['id']}] {n.get('error_type','?')} | "
                         f"cmd: {n.get('command','?')}")
            stderr_excerpt = (n.get("stderr") or "")[:600]
            lines.append("  stderr:")
            for sl in stderr_excerpt.splitlines():
                lines.append(f"    {sl}")
            lines.append("")

    # ── Error relationships ───────────────────────────────────────────────────
    if edges:
        lines.append("── ERROR RELATIONSHIPS ──")
        for e in edges[-20:]:  # last 20 edges
            lines.append(
                f"  {e.get('from','?')} → {e.get('to','?')}  "
                f"[{e.get('relation','?')}]  {e.get('description','')}"
            )
        lines.append("")

    # ── Current failure (the one that just triggered deep mode) ───────────────
    lines.append("── CURRENT ERROR (just occurred) ──")
    lines.append(f"  command: {current_command}")
    lines.append("  stderr:")
    for sl in current_stderr[:800].splitlines():
        lines.append(f"    {sl}")
    lines.append("")
    lines.append("=" * 60)

    return "\n".join(lines)


# ── Internal utilities ────────────────────────────────────────────────────────

def _empty_graph(cwd: Path) -> dict:
    return {
        "version": "1",
        "project": {
            "name":         cwd.name,
            "path":         str(cwd),
            "created_at":   _now_iso(),
            "last_updated": _now_iso(),
        },
        "stats":  {},
        "nodes":  [],
        "edges":  [],
    }


def _update_stats(graph: dict) -> None:
    graph["stats"] = get_stats(graph)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _fingerprint(node: dict) -> str:
    """Recreate the fingerprint from a stored node using error_parser logic."""
    from debug404.error_parser import _make_fp
    return _make_fp(
        node.get("error_type", ""),
        node.get("file_hint"),
        node.get("line_hint"),
    )


def _most_recent_node(nodes: list[dict], exclude_id: str) -> dict | None:
    for node in reversed(nodes):
        if node["id"] != exclude_id:
            return node
    return None


def _edge(from_id: str, to_id: str, relation: str, description: str) -> dict:
    return {
        "from":        from_id,
        "to":          to_id,
        "relation":    relation,
        "description": description,
        "timestamp":   _now_iso(),
    }
