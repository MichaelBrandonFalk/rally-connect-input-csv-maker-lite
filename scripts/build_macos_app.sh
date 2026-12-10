#!/bin/zsh
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(tr -d '\n' < "$ROOT_DIR/VERSION")"
VERSION_LABEL="${VERSION%.*}"
APP_NAME="Rally Connect Input CSV Maker Lite V${VERSION_LABEL}"
APP_PATH="$ROOT_DIR/dist/$APP_NAME.app"
BUILD_ROOT="$ROOT_DIR/build/macos-v$VERSION"
VENV_DIR="$BUILD_ROOT/venv"
PYINSTALLER_WORK="$BUILD_ROOT/pyinstaller"
SPEC_PATH="$ROOT_DIR/rally_connect_input_csv_maker_macos.spec"
VERIFY_SCRIPT="$ROOT_DIR/scripts/verify_macos_app.py"

PYTHON_CANDIDATES=()
if [[ -n "${PYTHON312:-}" ]]; then
  PYTHON_CANDIDATES+=("$PYTHON312")
fi
PYTHON_CANDIDATES+=(
  "/Users/brandon.falk/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"
  "python3.12"
  "python3.13"
)

BASE_PYTHON=""
for candidate in "${PYTHON_CANDIDATES[@]}"; do
  if command -v "$candidate" >/dev/null 2>&1; then
    version="$("$candidate" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
    if [[ "$version" == "3.12" || "$version" == "3.13" ]]; then
      BASE_PYTHON="$candidate"
      break
    fi
  fi
done

if [[ -z "$BASE_PYTHON" ]]; then
  echo "Could not find stable Python 3.12 or 3.13. Set PYTHON312 to a Python 3.12/3.13 executable." >&2
  exit 1
fi

echo "Building $APP_NAME with $("$BASE_PYTHON" -V)"

rm -rf "$BUILD_ROOT" "$APP_PATH" "$ROOT_DIR/dist/$APP_NAME"
mkdir -p "$BUILD_ROOT" "$ROOT_DIR/dist"

"$BASE_PYTHON" -m venv "$VENV_DIR"
"$BASE_PYTHON" "$ROOT_DIR/scripts/release_metadata.py"
"$VENV_DIR/bin/python" -m pip install -e "$ROOT_DIR" "pyinstaller>=6,<7"

"$VENV_DIR/bin/pyinstaller" \
  --clean \
  --noconfirm \
  --workpath "$PYINSTALLER_WORK" \
  --distpath "$ROOT_DIR/dist" \
  "$SPEC_PATH"

if [[ ! -d "$APP_PATH" ]]; then
  echo "PyInstaller did not create expected app: $APP_PATH" >&2
  exit 1
fi

cp "$ROOT_DIR/build/release-metadata/app-version.json" "$APP_PATH/Contents/MacOS/app-version.json"
codesign --force --deep --sign - "$APP_PATH"
codesign --verify --deep --strict --verbose=4 "$APP_PATH"

"$VENV_DIR/bin/python" "$VERIFY_SCRIPT" "$APP_PATH"
"$VENV_DIR/bin/python" "$ROOT_DIR/scripts/verify_release_metadata.py" "$APP_PATH"

if [[ "${RUN_APP_SMOKE_TEST:-0}" == "1" ]]; then
  RALLY_CONNECT_SMOKE_TEST=1 "$APP_PATH/Contents/MacOS/rally-connect-input-csv-maker-lite"
fi

echo "Built signed self-contained app: $APP_PATH"
