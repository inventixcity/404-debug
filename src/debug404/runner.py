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
            keeps a bounded excerpt of them for later AI analysis.

Bounded stderr capture
══════════════════════
A long build can write megabytes of stderr, but the analysis only needs a
diagnostic excerpt. We keep the first CAPTURE_HEAD_BYTES (where compilers
report the first error) and the last CAPTURE_TAIL_BYTES (where interpreters
print the traceback), joined by a marker that says how much was dropped.
Every byte is still read and forwarded to the terminal; only the retained
copy is bounded, so memory stays constant regardless of output size.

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

# How much of the child's stderr is kept for analysis. Output that fits in
# CAPTURE_HEAD_BYTES + CAPTURE_TAIL_BYTES is returned unchanged.
CAPTURE_HEAD_BYTES = 32 * 1024
CAPTURE_TAIL_BYTES = 32 * 1024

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
        stderr_text — stderr decoded as UTF-8 (replacement chars on bad bytes).
                      Long output is reduced to its head and tail around a
                      truncation marker; see ``_BoundedCapture``.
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

    captured = _BoundedCapture(CAPTURE_HEAD_BYTES, CAPTURE_TAIL_BYTES)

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
    # Mirrors stderr to the user's terminal AND keeps a bounded excerpt of it
    # for the AI call.
    # We write to stderr so the user sees error messages in-place, at the same
    # position they would appear if running the command directly.
    def _capture_stderr() -> None:
        try:
            for chunk in iter(lambda: proc.stderr.read(4096), b""):
                _write_bytes_to_stderr(chunk)
                captured.feed(chunk)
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

    return exit_code, captured.text()


# ── Bounded capture ───────────────────────────────────────────────────────────

class _BoundedCapture:
    """
    Keep the first *head_limit* and the last *tail_limit* bytes of a stream.

    Bytes in between are counted but not stored. When nothing was dropped,
    ``text()`` decodes the stream exactly as a full capture would.
    """

    def __init__(self, head_limit: int, tail_limit: int) -> None:
        self._head_limit = head_limit
        self._tail_limit = tail_limit
        self._head = bytearray()
        self._tail = bytearray()
        self._dropped = 0

    def feed(self, chunk: bytes) -> None:
        room = self._head_limit - len(self._head)
        if room > 0:
            self._head += chunk[:room]
            chunk = chunk[room:]
        if not chunk:
            return
        self._tail += chunk
        excess = len(self._tail) - self._tail_limit
        if excess > 0:
            del self._tail[:excess]
            self._dropped += excess

    def text(self) -> str:
        if not self._dropped:
            return bytes(self._head + self._tail).decode("utf-8", errors="replace")

        head = bytes(self._head)
        tail = bytes(self._tail)
        # Cut points fall on arbitrary bytes; move them to character
        # boundaries so a split UTF-8 sequence does not decode as U+FFFD.
        head_cut = _utf8_boundary_before(head)
        tail_start = _utf8_boundary_after(tail)
        dropped = self._dropped + (len(head) - head_cut) + tail_start
        marker = f"\n... [{dropped} bytes of output omitted] ...\n"
        return (
            head[:head_cut].decode("utf-8", errors="replace")
            + marker
            + tail[tail_start:].decode("utf-8", errors="replace")
        )


def _is_continuation(byte: int) -> bool:
    return byte & 0xC0 == 0x80


def _utf8_boundary_before(data: bytes) -> int:
    """Length of the longest prefix of *data* that ends on a UTF-8 boundary."""
    end = len(data)
    # Walk back over continuation bytes to the lead byte of the last sequence.
    i = end - 1
    while i >= 0 and end - i <= 4 and _is_continuation(data[i]):
        i -= 1
    if i < 0 or end - i > 4:
        return end  # not UTF-8 here; leave it to errors="replace"
    lead = data[i]
    if 0xC0 <= lead < 0xE0:
        needed = 2
    elif 0xE0 <= lead < 0xF0:
        needed = 3
    elif 0xF0 <= lead < 0xF8:
        needed = 4
    else:
        return end  # ASCII or an invalid lead byte
    return end if end - i >= needed else i


def _utf8_boundary_after(data: bytes) -> int:
    """Skip up to three leading continuation bytes of a split sequence."""
    i = 0
    while i < len(data) and i < 3 and _is_continuation(data[i]):
        i += 1
    return i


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
