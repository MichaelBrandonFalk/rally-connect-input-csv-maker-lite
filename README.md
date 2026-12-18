# Rally Connect Input CSV Maker Lite

Version 1.3.0. A separate desktop app derived from Rally Connect Input CSV Maker.
The original app and repository are unchanged.

V1.3 fixes Smart Sheet matching for season-prefixed WhatsOn episode numbers at episode 100
and above. An exact S<season>E<episode> reference confirms decoding (1100 -> 100 for S01E100).
Plain episode numbers confirmed by that reference remain unchanged; contradictions are not guessed.
The in-app mapping guide documents this transform. V1.3 is released for macOS,
Windows x64, and Linux Mint x64, with previous releases preserved.

V1.2 adds Sweet Suite installed-version metadata and a verified public release manifest.
`VERSION` is canonical. See [Sweet Suite integration](docs/sweet_suite_integration.md).

V1.1 fixes native packaging verification and workbook file locks found during initial cross-platform testing. V1.0 is preserved locally.

## Workflow

1. Select a WhatsOn spreadsheet or CSV.
2. Optionally select Avails and Metadata Smart Sheet files and additional sources.
3. Select publish type and endpoints, then build the workbook, CSV, and warning report.
4. Use Validator to check an existing CSV.

Lite contains no Connector or CVP databases, loaders, enrichment passes, or settings.
All metadata comes from uploaded inputs, explicit mappings, or documented defaults.
The output schema remains compatible, including CVP-named identifiers supplied by inputs.
SourceMedia is preserved from uploaded data, never looked up or invented.

## Mappings

Settings > Show Mappings > Export Mappings writes a readable Excel workbook:

- Read First: workflow and source priority notes.
- Field Guide: one row per output field, source order, exact aliases, transformations.
- Source Priority: detailed per-source behavior, overrides, and formulas.

Exports use 12-point text, wrapped content, fitted row heights, alternating rows,
filters, frozen headers, and print settings. When a WhatsOn file is selected,
the guide identifies which actual input headers match each mapping.

Settings also supports a custom mapping JSON and output directory (Downloads by default).
Avails is the only VOD date source. Smart Sheet overrides only approved fields on strict matches.
Original validation, parent-row creation, date/genre/rating normalization, and endpoint defaults remain.

## Development

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests
.venv/bin/rally-connect-lite-app
```

## Packaging

macOS: `scripts/build_macos_app.sh` uses stable Python 3.12/3.13, bundles dependencies,
ad-hoc signs the app, and verifies its self-contained runtime.
Windows: `scripts/build_windows.ps1`. Linux Mint 21+: `scripts/build_linux_mint.sh`.
GitHub Actions builds native Windows and Linux packages on version tags.
Each version has its own app bundle; existing releases are preserved.
