"""
Allows the package to be run as:  python -m debug404
Useful for development and PyInstaller's entry point.
"""
import atexit
import sys

if sys.platform == "win32":
    # Force the Windows console to accept UTF-8 so Rich can render Unicode
    # symbols (✔, ✖, ℹ, ⚠, etc.) without hitting cp1252 encoding errors.
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        ctypes.windll.kernel32.SetConsoleCP(65001)
    except Exception:
        pass
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    # Detect double-click: GetConsoleProcessList returns 1 when this process
    # is the sole owner of the console (i.e. Windows created it for us).
    # In a real terminal the parent shell also appears in the list (count >= 2).
    _double_clicked = False
    if getattr(sys, "frozen", False):
        try:
            import ctypes as _ct
            _pids = (_ct.c_uint * 16)()
            _double_clicked = (_ct.windll.kernel32.GetConsoleProcessList(_pids, 16) == 1)
        except Exception:
            pass

    if _double_clicked:
        @atexit.register
        def _pause_before_close() -> None:
            print("\n  Press Enter to close this window...", end="", flush=True)
            try:
                input()
            except Exception:
                pass

from debug404.cli import main

if __name__ == "__main__":
    main()
