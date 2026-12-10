# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import runpy

from PyInstaller.utils.hooks import collect_data_files


ROOT = Path(SPECPATH)
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
VERSION_LABEL = ".".join(VERSION.split(".")[:2])
DISPLAY_VERSION = f"V{VERSION_LABEL}"
APP_NAME = f"Rally Connect Input CSV Maker Lite {DISPLAY_VERSION}"
release = runpy.run_path(str(ROOT / "scripts/release_metadata.py"))
metadata_dir = release["prepare"]()
BUNDLE_ID = release["BUNDLE_ID"]
ICON_PATH = ROOT / "assets" / "rally_connect_input_csv_maker_icon.icns"

datas = collect_data_files("rally_connect_input_csv_maker")

a = Analysis(
    ["scripts/pyinstaller_app_entry.py"],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=["openpyxl.cell._writer"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="rally-connect-input-csv-maker-lite",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)

app = BUNDLE(
    coll,
    name=f"{APP_NAME}.app",
    icon=str(ICON_PATH),
    bundle_identifier=BUNDLE_ID,
    info_plist={
        "CFBundleDisplayName": APP_NAME,
        "CFBundleName": APP_NAME,
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
    },
)
