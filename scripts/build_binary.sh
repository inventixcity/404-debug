#!/usr/bin/env bash
# =============================================================================
# scripts/build_binary.sh
#
# Build a standalone 404-debug binary using PyInstaller.
#
# Usage
# ─────
#   ./scripts/build_binary.sh            # auto-detects platform
#   ./scripts/build_binary.sh --clean    # wipe dist/ and build/ first
#
# Output
# ──────
#   dist/404          (Linux / macOS)
#   dist/404.exe      (Windows — run from Git Bash / WSL)
#
# Notes
# ─────
# • The resulting binary bundles the Python interpreter and all dependencies.
#   Expect it to be ~80–120 MB due to litellm's many optional deps.
# • For distribution to students, `pipx install 404-debug` is strongly
#   preferred over this binary — it is faster to install and smaller.
# • Use this script only when you need a zero-dependency executable, e.g.
#   for lab machines that cannot run pip.
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# ── Parse arguments ───────────────────────────────────────────────────────────
CLEAN=false
for arg in "$@"; do
  case "$arg" in
    --clean) CLEAN=true ;;
    *) echo "Unknown argument: $arg"; exit 1 ;;
  esac
done

cd "$PROJECT_ROOT"

# ── Optional clean ────────────────────────────────────────────────────────────
if $CLEAN; then
  echo "[404-debug] Cleaning previous build artefacts…"
  rm -rf dist/ build/
fi

# ── Ensure PyInstaller is available ──────────────────────────────────────────
echo "[404-debug] Installing/verifying build dependencies…"
pip install --quiet "pyinstaller>=6.0.0"
# Install the package itself in editable mode so PyInstaller can find it.
pip install --quiet -e .

# ── Detect platform for output name ──────────────────────────────────────────
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || "$OSTYPE" == "win32" ]]; then
  EXE_SUFFIX=".exe"
else
  EXE_SUFFIX=""
fi

echo "[404-debug] Building standalone binary…"

pyinstaller \
  --name "404" \
  --onefile \
  --strip \
  --noconfirm \
  --clean \
  \
  # litellm uses importlib.metadata and dynamic provider discovery;
  # these hidden-imports ensure the providers the user configured still work.
  --hidden-import "litellm" \
  --hidden-import "litellm.utils" \
  --hidden-import "litellm.main" \
  --hidden-import "litellm.exceptions" \
  --hidden-import "litellm.integrations" \
  --hidden-import "platformdirs" \
  --hidden-import "rich" \
  --hidden-import "rich.console" \
  --hidden-import "rich.markdown" \
  --hidden-import "rich.panel" \
  --hidden-import "rich.prompt" \
  --hidden-import "rich.status" \
  --hidden-import "typer" \
  \
  # litellm ships JSON provider config files; collect them all.
  --collect-data "litellm" \
  \
  "src/debug404/__main__.py"

echo ""
echo "[404-debug] ✔  Binary built at: dist/404${EXE_SUFFIX}"
echo "[404-debug]    Copy it to any directory in \$PATH to install system-wide."
echo ""
echo "  sudo cp dist/404${EXE_SUFFIX} /usr/local/bin/404   # Linux/macOS"
echo "  copy dist\\404.exe C:\\Windows\\System32\\404.exe    # Windows"
