#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(tr -d '\n' < "$ROOT_DIR/VERSION")"
VERSION_LABEL="${VERSION%.*}"
APP_NAME="Rally Connect Input CSV Maker Lite V${VERSION_LABEL}"
BUILD_ROOT="$ROOT_DIR/build/linux-mint-v$VERSION"
VENV_DIR="$BUILD_ROOT/venv"
PYINSTALLER_WORK="$BUILD_ROOT/pyinstaller"
APP_PATH="$ROOT_DIR/dist/$APP_NAME"
PACKAGE_DIR="$ROOT_DIR/dist/packages"
PORTABLE_ROOT="$BUILD_ROOT/$APP_NAME Linux x64"
PORTABLE_ARCHIVE="$PACKAGE_DIR/$APP_NAME Linux Mint x64.tar.gz"
DEB_ROOT="$BUILD_ROOT/deb"
DEB_PATH="$PACKAGE_DIR/$APP_NAME Linux Mint amd64.deb"

rm -rf "$BUILD_ROOT" "$APP_PATH"
mkdir -p "$BUILD_ROOT" "$PACKAGE_DIR"

python3 -m venv "$VENV_DIR"
python3 "$ROOT_DIR/scripts/release_metadata.py"
"$VENV_DIR/bin/python" -m pip install --disable-pip-version-check -e "$ROOT_DIR" "pyinstaller>=6,<7"
"$VENV_DIR/bin/python" -m unittest discover -s "$ROOT_DIR/tests"
"$VENV_DIR/bin/pyinstaller" \
  --clean \
  --noconfirm \
  --workpath "$PYINSTALLER_WORK" \
  --distpath "$ROOT_DIR/dist" \
  "$ROOT_DIR/rally_connect_input_csv_maker_desktop.spec"

cp "$ROOT_DIR/build/release-metadata/app-version.json" "$APP_PATH/app-version.json"
"$VENV_DIR/bin/python" "$ROOT_DIR/scripts/verify_release_metadata.py" "$APP_PATH"
RALLY_CONNECT_SMOKE_TEST=1 "$APP_PATH/rally-connect-input-csv-maker-lite"
xvfb-run -a env RALLY_CONNECT_GUI_SMOKE_TEST=1 "$APP_PATH/rally-connect-input-csv-maker-lite"
"$VENV_DIR/bin/python" "$ROOT_DIR/scripts/verify_desktop_bundle.py" "$APP_PATH" "rally-connect-input-csv-maker-lite"

mkdir -p "$PORTABLE_ROOT"
cp -R "$APP_PATH" "$PORTABLE_ROOT/app"
cp "$ROOT_DIR/packaging/LINUX_README.txt" "$PORTABLE_ROOT/README.txt"
cp "$ROOT_DIR/packaging/launch-linux.sh" "$PORTABLE_ROOT/Launch Rally Connect Input CSV Maker Lite.sh"
chmod +x "$PORTABLE_ROOT/Launch Rally Connect Input CSV Maker Lite.sh"
tar -czf "$PORTABLE_ARCHIVE" -C "$BUILD_ROOT" "$(basename "$PORTABLE_ROOT")"

INSTALL_DIR="$DEB_ROOT/opt/rally-connect-input-csv-maker-lite"
mkdir -p "$DEB_ROOT/DEBIAN" "$INSTALL_DIR" "$DEB_ROOT/usr/share/applications" "$DEB_ROOT/usr/share/pixmaps"
cp -R "$APP_PATH"/. "$INSTALL_DIR"/
cp "$ROOT_DIR/src/rally_connect_input_csv_maker/assets/rally_connect_input_csv_maker_icon.png" \
  "$DEB_ROOT/usr/share/pixmaps/rally-connect-input-csv-maker-lite.png"

INSTALLED_SIZE="$(du -sk "$DEB_ROOT/opt" | cut -f1)"
sed \
  -e "s/@VERSION@/$VERSION/g" \
  -e "s/@INSTALLED_SIZE@/$INSTALLED_SIZE/g" \
  "$ROOT_DIR/packaging/linux-control.template" > "$DEB_ROOT/DEBIAN/control"
cp "$ROOT_DIR/packaging/rally-connect-input-csv-maker-lite.desktop" "$DEB_ROOT/usr/share/applications/"
chmod 755 "$DEB_ROOT/DEBIAN" "$INSTALL_DIR/rally-connect-input-csv-maker-lite"
dpkg-deb --build --root-owner-group "$DEB_ROOT" "$DEB_PATH"
test "$(dpkg-deb -f "$DEB_PATH" Package)" = "rally-connect-input-csv-maker-lite"
test "$(dpkg-deb -f "$DEB_PATH" Version)" = "$VERSION"

EXTRACTED_DEB="$BUILD_ROOT/extracted-deb"
dpkg-deb --info "$DEB_PATH"
dpkg-deb --contents "$DEB_PATH" >/dev/null
dpkg-deb --extract "$DEB_PATH" "$EXTRACTED_DEB"
"$VENV_DIR/bin/python" "$ROOT_DIR/scripts/verify_release_metadata.py" "$EXTRACTED_DEB/opt/rally-connect-input-csv-maker-lite"
RALLY_CONNECT_SMOKE_TEST=1 "$EXTRACTED_DEB/opt/rally-connect-input-csv-maker-lite/rally-connect-input-csv-maker-lite"
xvfb-run -a env RALLY_CONNECT_GUI_SMOKE_TEST=1 \
  "$EXTRACTED_DEB/opt/rally-connect-input-csv-maker-lite/rally-connect-input-csv-maker-lite"

echo "Built Linux Mint packages:"
echo "  $DEB_PATH"
echo "  $PORTABLE_ARCHIVE"
