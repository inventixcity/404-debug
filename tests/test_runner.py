"""
Tests for runner.py — cross-platform subprocess execution.

These tests spin up real subprocesses to exercise the thread-based I/O piping
on whichever platform CI runs on.  We use `python -c "..."` for every test
because it is the only truly portable way to exercise stdout/stderr/exit-codes
without relying on shell built-ins that differ between cmd.exe and /bin/sh.
"""


from debug404.runner import run_command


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
        assert len(stderr) >= 100_000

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
