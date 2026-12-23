"""
Per-project cache of AI explanations.

File location (next to the error graph):
  <current_working_directory>/.404debug/explanations.json

A failure is looked up by a key built from everything that shapes the
answer: the parsed fingerprint, a digest of the full diagnostic text, the
command, the mode, the provider and the model.  The fingerprint alone is not
enough because different messages on the same line share one.

Only successful explanations are stored.  A missing, unreadable or malformed
cache file behaves like an empty cache, so a later run simply asks again.
Deep mode is never cached: its prompt includes the project history, which
changes with every recorded failure.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from debug404.graph import GRAPH_DIR

CACHE_FILE    = "explanations.json"
CACHE_VERSION = 1
MAX_ENTRIES   = 200

UNCACHED_MODES = frozenset({"deep"})


def cache_path(cwd: Path | None = None) -> Path:
    base = cwd or Path.cwd()
    return base / GRAPH_DIR / CACHE_FILE


def is_cacheable(mode: str) -> bool:
    return mode not in UNCACHED_MODES


def make_key(
    fingerprint: str,
    stderr: str,
    command: str,
    mode: str,
    provider: str,
    model: str,
) -> str:
    """A stable digest identifying one explanation request."""
    diagnostic = hashlib.sha256(stderr.encode("utf-8", "replace")).hexdigest()
    parts = [fingerprint, diagnostic, command, mode, provider, model]
    blob = json.dumps(parts, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("ascii")).hexdigest()


def lookup(key: str, cwd: Path | None = None) -> str | None:
    """The cached explanation for *key*, or None on a miss or bad entry."""
    entry = _load(cwd).get(key)
    if not isinstance(entry, dict):
        return None
    explanation = entry.get("explanation")
    if not isinstance(explanation, str) or not explanation.strip():
        return None
    return explanation


def store(key: str, explanation: str, cwd: Path | None = None) -> None:
    """
    Remember *explanation* under *key*, keeping at most ``MAX_ENTRIES``.

    The oldest entries are dropped first.  Failing to write the cache never
    fails the run: the explanation has already been shown.
    """
    if not explanation or not explanation.strip():
        return
    entries = _load(cwd)
    entries.pop(key, None)
    entries[key] = {"explanation": explanation, "stored_at": _now_iso()}
    while len(entries) > MAX_ENTRIES:
        del entries[next(iter(entries))]
    try:
        _write(cache_path(cwd), {"version": CACHE_VERSION, "entries": entries})
    except OSError:
        pass


# ── Internal ─────────────────────────────────────────────────────────────────

def _load(cwd: Path | None) -> dict:
    """Entries in insertion order (oldest first); empty if unusable."""
    try:
        with open(cache_path(cwd), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get("version") != CACHE_VERSION:
        return {}
    entries = data.get("entries")
    return dict(entries) if isinstance(entries, dict) else {}


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".explanations-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
