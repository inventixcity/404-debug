"""
Cross-platform subprocess wrapper — the highest-risk module in the codebase.

Design goals
════════════
  1. Stream stdout to the user's terminal in real-time so the wrapped program
     feels completely native (e.g. a long compilation shows progress live).
  2. Simultaneously capture stderr so the AI can analyse it after the process
     exits with a non-zero code.
  3. Never deadlock, even when both stdout and stderr produce large amounts of
     output concurrently.
  4. Work identically on Windows (cmd.exe), macOS (/bin/sh), and Linux (/bin/sh).

Why deadlocks happen with naïve piping
═══════════════════════════════════════
If we set stdout=PIPE and stderr=PIPE and then do a sequential blocking read
of each stream, the following deadlock can occur:

    Main thread:  proc.stdout.read()   ← blocks waiting for child stdout
    Child process: writes lots of stderr → OS stderr pipe buffer fills up
    Child process: blocks on stderr write, waiting for us to drain it
    → Neither side can proceed. Deadlock.

Python's own subprocess.communicate() avoids this by spawning two reader
threads internally. We do the same, but we also echo stdout to the terminal
in real-time instead of buffering it all in memory.

Solution: two daemon threads, one per stream
════════════════════════════════════════════
  Thread A  (stdout): reads raw bytes in 4 KiB chunks and writes them
            directly to sys.stdout.buffer so ANSI codes, progress bars, and
            colour output from the child all pass through untouched.

  Thread B  (stderr): reads raw bytes in 4 KiB chunks, mirrors them to
            sys.stderr.buffer (so the user sees errors in-place), and also
            appends them to a list for later AI analysis.

Both threads are joined before proc.wait() is called, guaranteeing that all
pipe data has been fully consumed before we inspect the exit code.

Why shell=True
══════════════
Users can pass compound shell expressions, e.g.:
    g++ main.cpp -o out && ./out

Only the system shell knows how to evaluate &&, ||, ;, pipes, and redirects.
  Unix    → /bin/sh -c "<command>"
  Windows → cmd.exe /C "<command>"

Both support && for sequential command chaining. Security is acceptable here
because the user is the one typing the command (local dev tool, not a server).

Why bytes mode (not text=True)
══════════════════════════════
Using text=True / universal_newlines=True adds a Python codec layer that can:
  - Buffer output in ways that break real-time streaming
  - Raise UnicodeDecodeError on programs that emit binary output (e.g. some
    compiled C programs write raw bytes before the actual error message)

We work in bytes throughout and decode manually with errors='replace' so that
non-UTF-8 bytes surface as the Unicode replacement character (U+FFFD) rather
than crashing the tool.
"""

from __future__ import annotations

import subprocess
import sys
import threading

# ── Public API ────────────────────────────────────────────────────────────────

def run_command(command: str, *, stdout_to_stderr: bool = False) -> tuple[int, str]:
    """
    Execute *command* in a system shell, stream stdout live, capture stderr.

    Parameters
    ----------
    command : str
        Full shell command string, e.g. ``"python script.py"`` or
        ``"g++ main.cpp -o out && ./out"``.
    stdout_to_stderr : bool
        Forward the child's stdout to our stderr instead of our stdout, so
        that our own stdout carries nothing but a machine-readable result.

    Returns
    -------
    (exit_code, stderr_text) : Tuple[int, str]
        exit_code   — the process exit code; 0 means success.
        stderr_text — full stderr decoded as UTF-8 (replacement chars on bad bytes).
    """
    # bufsize=0: disable Python-level pipe buffering so bytes arrive as soon
    # as the OS delivers them (no internal read-ahead delay).
    proc = subprocess.Popen(
        command,
        shell=True,          # interprets &&, ||, pipes, shell built-ins
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=0,           # unbuffered — see module docstring
    )

    stderr_chunks: list[bytes] = []

    # ── Thread A: stdout streamer ─────────────────────────────────────────────
    # Reads raw bytes from the child's stdout and writes them directly to the
    # parent process's stdout binary buffer. Using iter() with a sentinel value
    # of b"" is the canonical way to read until EOF without accidentally
    # blocking on an empty read that isn't EOF.
    forward = _write_bytes_to_stderr if stdout_to_stderr else _write_bytes_to_stdout

    def _stream_stdout() -> None:
        try:
            for chunk in iter(lambda: proc.stdout.read(4096), b""):
                forward(chunk)
        finally:
            # Always close the pipe end; this signals EOF to the OS.
            proc.stdout.close()

    # ── Thread B: stderr capturer ─────────────────────────────────────────────
    # Mirrors stderr to the user's terminal AND accumulates it for the AI call.
    # We write to stderr so the user sees error messages in-place, at the same
    # position they would appear if running the command directly.
    def _capture_stderr() -> None:
        try:
            for chunk in iter(lambda: proc.stderr.read(4096), b""):
                _write_bytes_to_stderr(chunk)
                stderr_chunks.append(chunk)
        finally:
            proc.stderr.close()

    # daemon=True means these threads will not prevent interpreter shutdown if
    # the main thread exits unexpectedly (e.g. the user presses Ctrl+C).
    t_out = threading.Thread(target=_stream_stdout, daemon=True)
    t_err = threading.Thread(target=_capture_stderr, daemon=True)

    t_out.start()
    t_err.start()

    # Join both threads BEFORE proc.wait(). If we called proc.wait() first and
    # the pipe buffers are full, the child can't exit because it's blocked on
    # a write — classic deadlock. Draining the pipes first lets the child exit.
    t_out.join()
    t_err.join()

    exit_code = proc.wait()

    stderr_text = b"".join(stderr_chunks).decode("utf-8", errors="replace")
    return exit_code, stderr_text


# ── Low-level write helpers ───────────────────────────────────────────────────
# These helpers abstract away the sys.stdout.buffer access so that the
# streaming threads work correctly in all Python execution environments:
#   - Normal terminal (has .buffer)
#   - IDEs / test runners that wrap sys.stdout with a TextIOWrapper (may not
#     have .buffer — we fall back to text decoding)
#   - Windows: same logic, since we do not rely on platform-specific APIs

def _write_bytes_to_stdout(chunk: bytes) -> None:
    if hasattr(sys.stdout, "buffer"):
        sys.stdout.buffer.write(chunk)
        sys.stdout.buffer.flush()
    else:
        sys.stdout.write(chunk.decode("utf-8", errors="replace"))
        sys.stdout.flush()


def _write_bytes_to_stderr(chunk: bytes) -> None:
    if hasattr(sys.stderr, "buffer"):
        sys.stderr.buffer.write(chunk)
        sys.stderr.buffer.flush()
    else:
        sys.stderr.write(chunk.decode("utf-8", errors="replace"))
        sys.stderr.flush()
