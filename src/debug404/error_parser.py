"""
Lightweight stderr error classifier — no external dependencies.

Parses common error patterns from Python, Go, C/C++, Java, Rust, JavaScript,
and generic programs to extract a structured error summary used by the graph.

Design constraints
══════════════════
• Pure regex — no AST, no language servers, no heavy deps.
• Graceful degradation: if no pattern matches, returns a sensible fallback.
• The fingerprint field is a short deterministic hash used for deduplication:
  two errors with the same fingerprint are "the same error" (possibly recurring).
"""

from __future__ import annotations

import hashlib
import re
import shlex
from dataclasses import dataclass


@dataclass
class ParsedError:
    error_type: str = "RuntimeError"
    language:   str = "unknown"
    file_hint:  str | None = None
    line_hint:  int | None = None
    summary:    str = ""
    fingerprint: str = ""    # short sha256 prefix for deduplication


# ── Pattern tables ────────────────────────────────────────────────────────────
# Each entry: (compiled regex, language, group mapping)
# Evaluated in order — first match wins.

_PYTHON_FILE_LINE = re.compile(r'File "(.+?)", line (\d+)')
_PYTHON_ERROR     = re.compile(
    r'^(\w+(?:Error|Exception|Warning|Interrupt|Signal|Exit|Fault)):?(.*)$', re.MULTILINE
)

# Go compiler diagnostics: an optional "# package" header, then one line per
# error as path.go:line:col: message (the column is missing in some older
# releases). Paths can be relative (./main.go, .\main.go) or absolute,
# including a Windows drive letter. Indented lines are test logs or panic
# traces, not compiler output.
_GO_PKG_HEADER    = re.compile(r'^# \S+', re.MULTILINE)
_GO_ERROR         = re.compile(
    r'^((?:[A-Za-z]:)?[^\s:][^:\n]*\.go):(\d+)(?::\d+)?:\s+(.+)$', re.MULTILINE
)
_GO_COMPILING_SUBCOMMANDS = frozenset({"build", "run", "test", "install"})

_CPP_ERROR        = re.compile(r'^(.+?):(\d+):\d+:\s+(?:fatal\s+)?error:\s+(.+)$', re.MULTILINE)
_CPP_LINK_ERROR   = re.compile(
    r'undefined reference to|linker command failed|ld returned', re.IGNORECASE
)

_JAVA_ERROR       = re.compile(r'^(.+?\.java):(\d+):\s+error:\s+(.+)$', re.MULTILINE)
_JAVA_EXCEPT      = re.compile(
    r'^(?:Exception in thread ".+?"?\s+)?(\w+(?:\.\w+)*(?:Exception|Error))(?::\s+(.+))?$',
    re.MULTILINE,
)

_RUST_ERROR       = re.compile(r'^error\[?(E\d+)?\]?:\s+(.+)$', re.MULTILINE)
_RUST_FILE        = re.compile(r'-->\s+(.+?):(\d+):')

_JS_ERROR         = re.compile(r'^(\w+(?:Error|Exception)):\s+(.+)$', re.MULTILINE)
_JS_FILE_LINE     = re.compile(r'at\s+.+?\s+\((.+?):(\d+):\d+\)')

_MAKE_ERROR       = re.compile(r'^make(?:\[\d+\])?: \*\*\* ', re.MULTILINE)
_SEGFAULT         = re.compile(
    r'segmentation fault|segfault|core dumped|access violation', re.IGNORECASE
)
_OOM              = re.compile(r'out of memory|MemoryError|cannot allocate', re.IGNORECASE)


def parse_error(stderr: str, command: str) -> ParsedError:
    """
    Extract structured error information from raw *stderr* text.

    Tries language-specific patterns first, falls back to generic heuristics.
    Always returns a valid ParsedError — never raises.
    """
    result = ParsedError()

    # ── Hard failures (cross-language) ───────────────────────────────────────
    if _SEGFAULT.search(stderr):
        result.error_type = "SegmentationFault"
        result.language   = _guess_language(command)
        result.summary    = "Segmentation fault / memory access violation"
        result.fingerprint = _make_fp("SegFault", None, None)
        return result

    if _OOM.search(stderr):
        result.error_type = "MemoryError"
        result.language   = _guess_language(command)
        result.summary    = "Out of memory"
        result.fingerprint = _make_fp("MemoryError", None, None)
        return result

    # ── Python ────────────────────────────────────────────────────────────────
    if _is_python(command, stderr):
        result.language = "python"

        m_err = _PYTHON_ERROR.search(stderr)
        if m_err:
            result.error_type = m_err.group(1)
            result.summary    = f"{m_err.group(1)}: {m_err.group(2).strip()}"[:120]

        m_file = _PYTHON_FILE_LINE.search(stderr)
        if m_file:
            result.file_hint = _basename(m_file.group(1))
            result.line_hint = int(m_file.group(2))

        result.fingerprint = _make_fp(result.error_type, result.file_hint, result.line_hint)
        return result

    # ── Go ────────────────────────────────────────────────────────────────────
    if _is_go(command, stderr):
        result.language = "go"

        m = _GO_ERROR.search(stderr)
        if m:
            result.error_type = "CompileError"
            result.file_hint  = _basename(m.group(1))
            result.line_hint  = int(m.group(2))
            result.summary    = f"CompileError: {m.group(3).strip()}"[:120]
        else:
            lines = [line.strip() for line in stderr.splitlines() if line.strip()]
            result.summary = lines[-1][:120] if lines else "Non-zero exit"

        result.fingerprint = _make_fp(result.error_type, result.file_hint, result.line_hint)
        return result

    # ── C / C++ ───────────────────────────────────────────────────────────────
    if _is_cpp(command, stderr):
        result.language = "cpp"

        if _CPP_LINK_ERROR.search(stderr):
            result.error_type = "LinkerError"
            result.summary    = "Linker error (undefined symbol or missing library)"
        else:
            m = _CPP_ERROR.search(stderr)
            if m:
                result.error_type = "CompileError"
                result.file_hint  = _basename(m.group(1))
                result.line_hint  = int(m.group(2))
                result.summary    = f"CompileError: {m.group(3).strip()}"[:120]

        result.fingerprint = _make_fp(result.error_type, result.file_hint, result.line_hint)
        return result

    # ── Java ──────────────────────────────────────────────────────────────────
    if _is_java(command, stderr):
        result.language = "java"

        m = _JAVA_ERROR.search(stderr)
        if m:
            result.error_type = "CompileError"
            result.file_hint  = _basename(m.group(1))
            result.line_hint  = int(m.group(2))
            result.summary    = f"CompileError: {m.group(3).strip()}"[:120]
        else:
            mx = _JAVA_EXCEPT.search(stderr)
            if mx:
                result.error_type = mx.group(1).split(".")[-1]
                result.summary    = f"{result.error_type}: {(mx.group(2) or '').strip()}"[:120]

        result.fingerprint = _make_fp(result.error_type, result.file_hint, result.line_hint)
        return result

    # ── Rust ─────────────────────────────────────────────────────────────────
    if _is_rust(command, stderr):
        result.language = "rust"

        m = _RUST_ERROR.search(stderr)
        if m:
            code = m.group(1) or ""
            result.error_type = f"RustError{code}"
            label = f"error[{code}]" if code else "error"
            result.summary    = f"{label}: {m.group(2).strip()}"[:120]

        mf = _RUST_FILE.search(stderr)
        if mf:
            result.file_hint = _basename(mf.group(1))
            result.line_hint = int(mf.group(2))

        result.fingerprint = _make_fp(result.error_type, result.file_hint, result.line_hint)
        return result

    # ── JavaScript / Node ────────────────────────────────────────────────────
    if _is_js(command, stderr):
        result.language = "javascript"

        m = _JS_ERROR.search(stderr)
        if m:
            result.error_type = m.group(1)
            result.summary    = f"{m.group(1)}: {m.group(2).strip()}"[:120]

        mf = _JS_FILE_LINE.search(stderr)
        if mf:
            result.file_hint = _basename(mf.group(1))
            result.line_hint = int(mf.group(2))

        result.fingerprint = _make_fp(result.error_type, result.file_hint, result.line_hint)
        return result

    # ── Make / build system ───────────────────────────────────────────────────
    if _MAKE_ERROR.search(stderr):
        result.error_type = "BuildError"
        result.language   = "make"
        result.summary    = "Build failed (make error)"
        result.fingerprint = _make_fp("BuildError", None, None)
        return result

    # ── Generic fallback ──────────────────────────────────────────────────────
    # Take the last non-empty line of stderr as the summary.
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    result.summary = lines[-1][:120] if lines else "Non-zero exit"
    result.fingerprint = _make_fp("RuntimeError", None, None)
    return result


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_fp(error_type: str, file_hint: str | None, line_hint: int | None) -> str:
    """Short deterministic fingerprint for deduplication."""
    raw = f"{error_type}|{file_hint or ''}|{line_hint or ''}"
    return hashlib.sha256(raw.encode()).hexdigest()[:10]


def _basename(path: str) -> str:
    return path.replace("\\", "/").split("/")[-1]


_PYTHON_EXE = re.compile(r"^(?:python[\d.]*|py)$")
# gcc, g++, clang, clang++, cc and c++, with an optional version suffix
# (gcc-13) or target prefix (x86_64-w64-mingw32-gcc).
_CPP_EXE = re.compile(r"(?:^|-)(?:gcc|g\+\+|clang|clang\+\+|cc|c\+\+)(?:-\d[\d.]*)?$")
_JS_EXE = frozenset({"node", "nodejs", "nodemon", "npm", "npx", "pnpm", "yarn", "deno", "bun"})


def _command_tokens(command: str) -> list[str]:
    """
    Split *command* into lowercase program names: each token's basename,
    without a Windows ``.exe`` suffix. Detectors compare whole tokens so
    that ``cc`` does not match ``success.py`` and ``node`` does not match
    ``nodes.txt``.
    """
    # Backslashes are Windows path separators here, not shell escapes.
    unix_style = command.replace("\\", "/")
    try:
        parts = shlex.split(unix_style)
    except ValueError:
        parts = unix_style.split()
    tokens = []
    for part in parts:
        name = _basename(part).lower()
        if name.endswith(".exe"):
            name = name[:-4]
        tokens.append(name)
    return tokens


def _guess_language(command: str) -> str:
    tokens = _command_tokens(command)
    if any(_PYTHON_EXE.match(t) for t in tokens):
        return "python"
    if _is_go_command(tokens):
        return "go"
    if any(_CPP_EXE.search(t) for t in tokens):
        return "cpp"
    if "javac" in tokens or "java" in tokens:
        return "java"
    if "cargo" in tokens or "rustc" in tokens:
        return "rust"
    if any(t in _JS_EXE for t in tokens):
        return "javascript"
    return "unknown"


def _is_python(command: str, stderr: str) -> bool:
    tokens = _command_tokens(command)
    return any(_PYTHON_EXE.match(t) for t in tokens) or 'File "' in stderr or "Traceback" in stderr


def _is_go_command(tokens: list[str]) -> bool:
    """True for ``go build``, ``go run``, ``go test`` or ``go install``."""
    return any(
        tok == "go" and nxt in _GO_COMPILING_SUBCOMMANDS
        for tok, nxt in zip(tokens, tokens[1:])
    )


def _is_go(command: str, stderr: str) -> bool:
    # A build script (make, a shell script) can run the Go compiler too: its
    # output starts with a "# package" header followed by .go locations.
    return _is_go_command(_command_tokens(command)) or bool(
        _GO_PKG_HEADER.search(stderr) and _GO_ERROR.search(stderr)
    )


def _is_cpp(command: str, stderr: str) -> bool:
    return any(_CPP_EXE.search(t) for t in _command_tokens(command))


def _is_java(command: str, stderr: str) -> bool:
    tokens = _command_tokens(command)
    return "javac" in tokens or "java" in tokens or ".java:" in stderr


def _is_rust(command: str, stderr: str) -> bool:
    tokens = _command_tokens(command)
    return "cargo" in tokens or "rustc" in tokens or "error[E" in stderr


def _is_js(command: str, stderr: str) -> bool:
    return any(t in _JS_EXE for t in _command_tokens(command))
