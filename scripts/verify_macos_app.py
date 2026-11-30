from __future__ import annotations

import subprocess
import sys
from pathlib import Path


FORBIDDEN_REFERENCES = [
    b"/opt/homebrew/Cellar/python@3.14",
    b"python@3.14",
    b"rally-connect-input-csv-maker-lite/.venv",
    b"/.venv/",
    b".venv/bin/python",
]


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: verify_macos_app.py <app path>", file=sys.stderr)
        return 2

    app_path = Path(sys.argv[1]).resolve()
    if not app_path.is_dir():
        print(f"App not found: {app_path}", file=sys.stderr)
        return 1

    codesign = subprocess.run(
        ["codesign", "--verify", "--deep", "--strict", "--verbose=4", str(app_path)],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if codesign.returncode != 0:
        print(codesign.stdout, file=sys.stderr)
        return codesign.returncode

    bad_refs: list[str] = []
    for path in app_path.rglob("*"):
        if not path.is_file():
            continue
        try:
            data = path.read_bytes()
        except OSError as exc:
            bad_refs.append(f"{path}: could not read ({exc})")
            continue
        for needle in FORBIDDEN_REFERENCES:
            if needle in data:
                bad_refs.append(f"{path}: contains forbidden reference {needle.decode('utf-8', errors='replace')}")

    if bad_refs:
        print("Forbidden runtime references found:", file=sys.stderr)
        for ref in bad_refs:
            print(f"  {ref}", file=sys.stderr)
        return 1

    print(f"Verified signed self-contained app: {app_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
