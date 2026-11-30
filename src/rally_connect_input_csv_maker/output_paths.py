from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class OutputPaths:
    workbook: Path
    csv: Path
    warnings: Path


def build_output_paths(input_path: Path, output_dir: Path | None = None, timestamp: datetime | None = None) -> OutputPaths:
    input_path = input_path.expanduser()
    timestamp = timestamp or datetime.now()
    stamp = timestamp.strftime("%Y_%m_%d_%H_%M_%S")
    stem = _safe_stem(input_path.stem)
    base = f"{stem}_{stamp}"
    folder = output_dir.expanduser() if output_dir else Path("outputs")
    return OutputPaths(
        workbook=folder / f"{base}.xlsx",
        csv=folder / f"{base}.csv",
        warnings=folder / f"{base}_warning.csv",
    )


def _safe_stem(value: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_")
    return clean or "rally_connect_input"
