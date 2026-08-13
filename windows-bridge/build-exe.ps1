<#
.SYNOPSIS
    Build a standalone neewer-bridge.exe with PyInstaller.

.DESCRIPTION
    Produces a single self-contained executable (in the "dist" folder) that
    bundles Python, bleak and aiohttp, so the target PC does not need Python
    installed. config.ini is read from the same folder as the .exe at runtime.

    Run this once on a machine that has Python installed; you can then copy
    dist\neewer-bridge.exe (plus a config.ini) to the PC that runs the light.

.PARAMETER Python
    Path to python.exe used to build. Defaults to "python" on PATH.

.EXAMPLE
    .\build-exe.ps1
#>

param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
Push-Location $scriptDir
try {
    Write-Host "Installing build dependencies..."
    & $Python -m pip install -r requirements.txt pyinstaller

    Write-Host "Building neewer-bridge.exe..."
    & $Python -m PyInstaller `
        --onefile `
        --console `
        --name neewer-bridge `
        --collect-all bleak `
        neewer_bridge.py

    $exe = Join-Path $scriptDir "dist\neewer-bridge.exe"
    Write-Host ""
    Write-Host "Done. Executable: $exe"
    Write-Host "Copy it somewhere permanent, put a config.ini next to it, then run:"
    Write-Host "  .\neewer-bridge.exe --scan"
    Write-Host "  .\neewer-bridge.exe"
}
finally {
    Pop-Location
}
