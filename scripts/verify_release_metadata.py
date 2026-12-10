import json
import plistlib
import sys
from pathlib import Path
from release_metadata import APP_ID, BUNDLE_ID, release_version


def verify(bundle):
    bundle = Path(bundle)
    version = release_version()
    if bundle.suffix == ".app":
        with (bundle / "Contents/Info.plist").open("rb") as handle:
            info = plistlib.load(handle)
        assert info["CFBundleIdentifier"] == BUNDLE_ID, info
        assert info["CFBundleShortVersionString"] == version, info
        assert info["CFBundleVersion"] == version, info
        folder = bundle / "Contents/MacOS"
    else:
        folder = bundle
    data = json.loads((folder / "app-version.json").read_text())
    assert data == {"appId": APP_ID, "version": version}, data
    print(f"Verified installed metadata {version}: {folder}")


if __name__ == "__main__":
    verify(sys.argv[1])
