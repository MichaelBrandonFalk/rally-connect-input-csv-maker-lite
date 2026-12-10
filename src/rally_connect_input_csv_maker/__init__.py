"""Rally Connect Input CSV Maker Lite."""

from pathlib import Path

_package_version = Path(__file__).with_name("_version.txt")
_source_version = Path(__file__).resolve().parents[2] / "VERSION"
__version__ = (_source_version if _source_version.exists() else _package_version).read_text().strip()
