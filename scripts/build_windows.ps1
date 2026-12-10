$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Version = (Get-Content (Join-Path $Root "VERSION") -Raw).Trim()
$VersionLabel = (($Version -split '\.')[0..1] -join '.')
$AppName = "Rally Connect Input CSV Maker Lite V$VersionLabel"
$BuildRoot = Join-Path $Root "build/windows-v$Version"
$Venv = Join-Path $BuildRoot "venv"
$PyInstallerWork = Join-Path $BuildRoot "pyinstaller"
$AppPath = Join-Path $Root "dist/$AppName"
$PackageRoot = Join-Path $BuildRoot "$AppName Windows x64"
$PackageDir = Join-Path $Root "dist/packages"
$ZipPath = Join-Path $PackageDir "$AppName Windows x64.zip"

Remove-Item -Recurse -Force $BuildRoot, $AppPath -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $BuildRoot, $PackageDir | Out-Null

python -m venv $Venv
python (Join-Path $Root "scripts/release_metadata.py")
$Python = Join-Path $Venv "Scripts/python.exe"
$PyInstaller = Join-Path $Venv "Scripts/pyinstaller.exe"
& $Python -m pip install --disable-pip-version-check -e $Root "pyinstaller>=6,<7"
& $Python -m unittest discover -s (Join-Path $Root "tests")
if ($LASTEXITCODE -ne 0) { throw "Unit tests failed" }
& $PyInstaller --clean --noconfirm --workpath $PyInstallerWork --distpath (Join-Path $Root "dist") (Join-Path $Root "rally_connect_input_csv_maker_desktop.spec")

$Executable = Join-Path $AppPath "rally-connect-input-csv-maker-lite.exe"
Copy-Item (Join-Path $Root "build/release-metadata/app-version.json") (Join-Path $AppPath "app-version.json")
$ProductVersion = (Get-Item $Executable).VersionInfo.ProductVersion
if ($ProductVersion -ne $Version) { throw "ProductVersion mismatch: $ProductVersion vs $Version" }
Write-Output "Verified Windows ProductVersion: $ProductVersion"
$env:RALLY_CONNECT_SMOKE_TEST = "1"
& $Executable
if ($LASTEXITCODE -ne 0) { throw "Windows data smoke test failed with exit code $LASTEXITCODE" }
Remove-Item Env:RALLY_CONNECT_SMOKE_TEST

$env:RALLY_CONNECT_GUI_SMOKE_TEST = "1"
& $Executable
if ($LASTEXITCODE -ne 0) { throw "Windows GUI smoke test failed with exit code $LASTEXITCODE" }
Remove-Item Env:RALLY_CONNECT_GUI_SMOKE_TEST

& $Python (Join-Path $Root "scripts/verify_desktop_bundle.py") $AppPath "rally-connect-input-csv-maker-lite.exe"
if ($LASTEXITCODE -ne 0) { throw "Bundle verification failed" }
& $Python (Join-Path $Root "scripts/verify_release_metadata.py") $AppPath
if ($LASTEXITCODE -ne 0) { throw "Version sidecar verification failed" }

New-Item -ItemType Directory -Force $PackageRoot | Out-Null
Copy-Item -Recurse $AppPath (Join-Path $PackageRoot "app")
Copy-Item (Join-Path $Root "packaging/WINDOWS_README.txt") (Join-Path $PackageRoot "README.txt")
Remove-Item -Force $ZipPath -ErrorAction SilentlyContinue
Compress-Archive -Path $PackageRoot -DestinationPath $ZipPath -CompressionLevel Optimal
Write-Output "Built Windows package: $ZipPath"
