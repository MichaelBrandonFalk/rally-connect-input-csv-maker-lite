# Sweet Suite: Lite Edition

- appId: `rally-connect-input-csv-maker-lite-downloads`
- Manifest: https://michaelbrandonfalk.github.io/rally-connect-input-csv-maker-lite-downloads/sweet-suite-release.json
- Canonical version: `VERSION`, currently `1.3.0` for all platforms.
- Edition name: `Rally Connect Input CSV Maker Lite`. Main Rally and mapping files are excluded.

## Package Identities

macOS retains `com.michaelbrandonfalk.rally-connect-input-csv-maker-lite.v1-1` as its
stable bundle ID going forward. CFBundleShortVersionString/CFBundleVersion use the
canonical full version. Current display name is `Rally Connect Input CSV Maker Lite V1.3`.
Legacy aliases are the V1.1 ID/display name, and the local V1.0 ID ending `.v1-0`
with display name `Rally Connect Input CSV Maker Lite V1.0`.

Windows retains `rally-connect-input-csv-maker-lite.exe`. Its ProductName and
FileDescription are `Rally Connect Input CSV Maker Lite`; ProductVersion is `1.3.0`.
It is a portable ZIP, not an installer: no MSI identity or uninstall-registry entry
exists, so DisplayName/DisplayVersion registry values do not apply. The legacy V1.1
portable folder name is `Rally Connect Input CSV Maker Lite V1.1 Windows x64`.

Linux retains DEB Package `rally-connect-input-csv-maker-lite`, with Version `1.3.0`,
amd64. Desktop name is `Rally Connect Input CSV Maker Lite`.

## Portable Version Detection

`app-version.json` contains `appId` and full `version` beside the executable:

- Mac ZIP: `Rally Connect Input CSV Maker Lite V1.3.app/Contents/MacOS/`.
- Windows ZIP: `Rally Connect Input CSV Maker Lite V1.3 Windows x64/app/`.
- Linux TAR.GZ: `Rally Connect Input CSV Maker Lite V1.3 Linux x64/app/`.
- Installed DEB: `/opt/rally-connect-input-csv-maker-lite/`.

Mac versions are detectable via plist; Windows V1.2 via PE ProductVersion or sidecar;
installed Linux via dpkg; Linux portable via sidecar. Historical portable packages
without sidecars may require legacy detection; do not substitute `0.0.0`.

## Release Workflow

Build scripts derive runtime/package/sidecar version fields from `VERSION`. Native
builds verify actual Windows ProductVersion, Mac plist/identity/signature, Linux
DEB Package/Version and extracted-install metadata. No updater is added.

Publish final app archives to the separate Lite downloads repository, preserving
all previous files. After the packages are live:

```sh
python scripts/generate_sweet_suite_manifest.py \
  --downloads-root ../rally-connect-input-csv-maker-lite-downloads
```

The generator reads the final public files in full and compares SHA-256 with the local
artifacts before creating schemaVersion 1 JSON. Commit/push the manifest in the Lite
downloads repository and verify the live root URL. Each record has its own version;
retain prior verified platform records if platforms release independently.
For a Mac-only release, add `--os macos`; the generator reverifies and retains the
existing Windows/Linux records rather than assigning them the new Mac version.

The checked Sweet Suite catalog lists Lite under the appId above for Mac, Windows,
and Linux. This integration publishes package metadata and the release manifest;
the catalog and manifest reader remain maintained in Sweet Suite's own repository.
