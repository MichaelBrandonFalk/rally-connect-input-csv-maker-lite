from __future__ import annotations

import sys
from pathlib import Path


FORBIDDEN_REFERENCES = (
    b"rally-connect-input-csv-maker-lite/.venv",
    b"rally-connect-input-csv-maker-lite\\.venv",
    b"/.venv/",
    b"\\.venv\\Scripts\\python",
    b"python@3.14",
)


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: verify_desktop_bundle.py <bundle directory> <executable name>", file=sys.stderr)
        return 2

    bundle_path = Path(sys.argv[1]).resolve()
    executable = bundle_path / sys.argv[2]
    if not bundle_path.is_dir():
        print(f"Bundle not found: {bundle_path}", file=sys.stderr)
        return 1
    if not executable.is_file():
        print(f"Executable not found: {executable}", file=sys.stderr)
        return 1

    required_suffixes = (
        Path("rally_connect_input_csv_maker/templates/rally_connect_input_template.xlsx"),
        Path("rally_connect_input_csv_maker/assets/rally_connect_input_csv_maker_icon.png"),
    )
    bundle_files = [path for path in bundle_path.rglob("*") if path.is_file()]
    relative_files = {path.relative_to(bundle_path) for path in bundle_files}
    if any('knowledge_base' in path.parts for path in relative_files):
        print('Lite must not contain knowledge-base databases.', file=sys.stderr)
        return 1
    missing = [suffix for suffix in required_suffixes if not any(path.parts[-len(suffix.parts):] == suffix.parts for path in relative_files)]
    if missing:
        print("Bundled data files are missing:", file=sys.stderr)
        for path in missing:
            print(f"  {path}", file=sys.stderr)
        return 1

    bad_refs: list[str] = []
    for path in bundle_files:
        try:
            data = path.read_bytes()
        except OSError as exc:
            bad_refs.append(f"{path}: could not read ({exc})")
            continue
        for needle in FORBIDDEN_REFERENCES:
            if needle in data:
                bad_refs.append(f"{path}: contains forbidden reference {needle!r}")

    if bad_refs:
        print("Forbidden runtime references found:", file=sys.stderr)
        for ref in bad_refs:
            print(f"  {ref}", file=sys.stderr)
        return 1

    print(f"Verified self-contained desktop bundle: {bundle_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
