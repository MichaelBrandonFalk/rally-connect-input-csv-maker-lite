# -*- mode: python ; coding: utf-8 -*-

import sys
import runpy
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files


ROOT = Path(SPECPATH)
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
VERSION_LABEL = ".".join(VERSION.split(".")[:2])
APP_NAME = f"Rally Connect Input CSV Maker Lite V{VERSION_LABEL}"
ICON_PATH = ROOT / "assets" / "rally_connect_input_csv_maker_icon.ico"
metadata_dir = runpy.run_path(str(ROOT / "scripts/release_metadata.py"))["prepare"]()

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
    version=str(metadata_dir / "windows-version.txt") if sys.platform == "win32" else None,
    disable_windowed_traceback=False,
    icon=str(ICON_PATH) if sys.platform == "win32" else None,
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
