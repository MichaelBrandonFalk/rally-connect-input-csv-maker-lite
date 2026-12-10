"""Canonical release identity and derived package metadata (no updater)."""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
APP_ID = "rally-connect-input-csv-maker-lite-downloads"
NAME = "Rally Connect Input CSV Maker Lite"
# Retain the identity of the most recently published install, then keep it stable.
BUNDLE_ID = "com.michaelbrandonfalk.rally-connect-input-csv-maker-lite.v1-1"


def release_version():
    version = (ROOT / "VERSION").read_text().strip()
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version) or version == "0.0.0":
        raise ValueError("VERSION must be a non-placeholder MAJOR.MINOR.PATCH")
    return version


def prepare():
    version = release_version()
    target = ROOT / "build" / "release-metadata"
    target.mkdir(parents=True, exist_ok=True)
    (target / "app-version.json").write_text(json.dumps({"appId": APP_ID, "version": version}, indent=2) + "\n")
    (ROOT / "src/rally_connect_input_csv_maker/_version.txt").write_text(version + "\n")
    numbers = tuple(map(int, version.split("."))) + (0,)
    resource = f'''VSVersionInfo(
      ffi=FixedFileInfo(filevers={numbers!r}, prodvers={numbers!r}, mask=0x3f,
        flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
      kids=[StringFileInfo([StringTable('040904B0', [
        StringStruct('CompanyName', 'Michael Brandon Falk'),
        StringStruct('FileDescription', '{NAME}'),
        StringStruct('FileVersion', '{version}'),
        StringStruct('ProductName', '{NAME}'),
        StringStruct('ProductVersion', '{version}'),
        StringStruct('OriginalFilename', 'rally-connect-input-csv-maker-lite.exe')
      ])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])
'''
    (target / "windows-version.txt").write_text(resource)
    return target


if __name__ == "__main__":
    print(prepare())
