# Build NovaTube.exe on Windows.
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1            # one-file exe
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -OneDir    # one-folder (faster start-up)
param([switch]$OneDir, [switch]$SkipTests)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment (.venv)..." -ForegroundColor Cyan
    py -3 -m venv .venv
}
$py = Join-Path $root ".venv\Scripts\python.exe"
& $py -m pip install --upgrade pip
& $py -m pip install -r requirements.txt -r requirements-dev.txt

if (-not $SkipTests) {
    Write-Host "Running tests..." -ForegroundColor Cyan
    $env:QT_QPA_PLATFORM = "offscreen"
    & $py -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
    Remove-Item Env:QT_QPA_PLATFORM
}

if ($OneDir) { $env:NOVATUBE_ONEDIR = "1" } else { Remove-Item Env:NOVATUBE_ONEDIR -ErrorAction SilentlyContinue }
Write-Host "Building with PyInstaller..." -ForegroundColor Cyan
& $py -m PyInstaller --noconfirm --clean packaging\novatube.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

if ($OneDir) {
    Write-Host "Done: dist\NovaTube\NovaTube.exe" -ForegroundColor Green
} else {
    Write-Host "Done: dist\NovaTube.exe" -ForegroundColor Green
}
