"""
Tests for runner.py — cross-platform subprocess execution.

These tests spin up real subprocesses to exercise the thread-based I/O piping
on whichever platform CI runs on.  We use `python -c "..."` for every test
because it is the only truly portable way to exercise stdout/stderr/exit-codes
without relying on shell built-ins that differ between cmd.exe and /bin/sh.
"""

from debug404 import runner
from debug404.runner import _BoundedCapture, run_command

CAPTURE_LIMIT = runner.CAPTURE_HEAD_BYTES + runner.CAPTURE_TAIL_BYTES


class TestExitCodes:
    def test_success_returns_zero(self):
        code, _ = run_command('python -c "import sys; sys.exit(0)"')
        assert code == 0

    def test_failure_returns_nonzero(self):
        code, _ = run_command('python -c "import sys; sys.exit(1)"')
        assert code == 1

    def test_exit_code_preserved_exactly(self):
        code, _ = run_command('python -c "import sys; sys.exit(42)"')
        assert code == 42


class TestStderrCapture:
    def test_stderr_is_captured(self):
        _, stderr = run_command(
            'python -c "import sys; sys.stderr.write(\'hello error\'); sys.exit(1)"'
        )
        assert "hello error" in stderr

    def test_stderr_empty_on_clean_exit(self):
        _, stderr = run_command('python -c "print(\'hello\')"')
        assert stderr.strip() == ""

    def test_multiline_stderr_captured(self):
        script = (
            'python -c "'
            "import sys; "
            "sys.stderr.write('line1\\n'); "
            "sys.stderr.write('line2\\n'); "
            "sys.exit(1)"
            '"'
        )
        _, stderr = run_command(script)
        assert "line1" in stderr
        assert "line2" in stderr


class TestEdgeCases:
    def test_large_stderr_does_not_deadlock(self):
        # 100 KB of stderr — enough to fill OS pipe buffers and trigger deadlock
        # if threads are not used correctly.
        script = (
            'python -c "'
            "import sys; "
            "sys.stderr.write('x' * 100_000); "
            "sys.exit(1)"
            '"'
        )
        code, stderr = run_command(script)
        assert code == 1
        assert stderr.startswith("x" * runner.CAPTURE_HEAD_BYTES)
        assert stderr.endswith("x" * runner.CAPTURE_TAIL_BYTES)
        assert f"[{100_000 - CAPTURE_LIMIT} bytes of output omitted]" in stderr

    def test_empty_command_output(self):
        code, stderr = run_command('python -c "pass"')
        assert code == 0
        assert stderr == ""

    def test_unicode_in_stderr(self):
        # Write raw UTF-8 bytes via stderr.buffer so no non-ASCII characters
        # appear in the shell command string — Windows cmd.exe cannot reliably
        # pass non-ASCII through its ANSI code page to the child process.
        # UTF-8 encoding of 'エラー' (U+30A8, U+30E9, U+30FC):
        utf8_bytes = r"b'\xe3\x82\xa8\xe3\x83\xa9\xe3\x83\xbc\n'"
        code, stderr = run_command(
            f'python -c "import sys; sys.stderr.buffer.write({utf8_bytes}); sys.exit(1)"'
        )
        assert code == 1
        assert len(stderr) > 0
        # Our runner decodes bytes as UTF-8, so the characters must survive intact.
        assert "エラー" in stderr   # エラー


class TestStdoutRouting:
    def test_stdout_goes_to_stdout_by_default(self, capfd):
        run_command('python -c "print(\'child-out\')"')
        out, err = capfd.readouterr()
        assert "child-out" in out
        assert "child-out" not in err

    def test_stdout_can_be_forwarded_to_stderr(self, capfd):
        code, stderr = run_command(
            'python -c "import sys; print(\'child-out\'); '
            "sys.stderr.write('child-err'); sys.exit(3)\"",
            stdout_to_stderr=True,
        )
        out, err = capfd.readouterr()
        assert code == 3
        assert out == ""
        assert "child-out" in err
        assert "child-err" in err
        # Only the child's own stderr is captured for analysis.
        assert "child-out" not in stderr
        assert "child-err" in stderr


class TestBoundedCapture:
    def test_long_output_on_both_pipes_is_streamed_and_excerpted(self, capfd):
        # Each stream writes ~1.9 MB, far beyond both the OS pipe buffers and
        # the capture limit, with distinct markers at the start and the end.
        script = (
            'python -c "'
            "import sys; "
            "sys.stderr.write('FIRST-ERR\\n'); "
            "[(print('out', i), sys.stderr.write('err %06d ' % i + 'y' * 80 + '\\n'))"
            " for i in range(20000)]; "
            "print('LAST-OUT'); "
            "sys.stderr.write('LAST-ERR\\n'); "
            "sys.exit(5)"
            '"'
        )
        code, stderr = run_command(script)
        out, err = capfd.readouterr()

        assert code == 5
        # Everything was forwarded to the terminal, not just the excerpt.
        assert out.count("out ") == 20000
        assert "LAST-OUT" in out
        assert err.count("err ") == 20000
        assert err.startswith("FIRST-ERR")
        assert err.rstrip().endswith("LAST-ERR")
        # Only a bounded excerpt was kept for analysis.
        assert stderr.splitlines()[0] == "FIRST-ERR"
        assert stderr.rstrip().endswith("LAST-ERR")
        assert "bytes of output omitted" in stderr
        assert "err 010000 " not in stderr
        assert len(stderr.encode("utf-8")) <= CAPTURE_LIMIT + 100

    def test_short_output_round_trips_unchanged(self):
        data = "line one\nエラー: two\n".encode() + b"\xff raw\n"
        capture = _BoundedCapture(16, 16)
        capture.feed(data[:5])
        capture.feed(data[5:])
        assert capture.text() == data.decode("utf-8", errors="replace")
        assert "omitted" not in capture.text()

    def test_output_exactly_at_the_limit_is_not_truncated(self):
        capture = _BoundedCapture(8, 8)
        capture.feed(b"a" * 8)
        capture.feed(b"b" * 8)
        assert capture.text() == "a" * 8 + "b" * 8

    def test_truncation_counts_dropped_bytes(self):
        capture = _BoundedCapture(4, 4)
        for chunk in (b"HEAD", b"middle", b"-more-", b"TAIL"):
            capture.feed(chunk)
        assert capture.text() == "HEAD\n... [12 bytes of output omitted] ...\nTAIL"

    def test_cuts_do_not_split_multibyte_characters(self):
        # "é" is two bytes and "エ" three, so both cut points land mid-character.
        capture = _BoundedCapture(5, 3)
        capture.feed("abcdé".encode() + b"-" * 20 + "エz".encode())
        assert capture.text() == "abcd\n... [25 bytes of output omitted] ...\nz"

    def test_invalid_bytes_at_the_cut_still_decode(self):
        capture = _BoundedCapture(3, 3)
        capture.feed(b"\x80\x80\x80" + b"-" * 10 + b"\x80\x80\x80")
        # Stray continuation bytes at the head are kept and replaced; at the
        # start of the tail they are indistinguishable from a split character
        # and are dropped with the rest of the middle.
        assert capture.text() == "\ufffd" * 3 + "\n... [13 bytes of output omitted] ...\n"
