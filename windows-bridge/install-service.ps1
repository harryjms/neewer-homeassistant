<#
.SYNOPSIS
    Install the Neewer bridge as a Windows service using NSSM.

.DESCRIPTION
    Registers neewer_bridge.py to run under Python as an auto-start Windows
    service that restarts automatically if it stops. Logs are written to the
    "logs" folder next to the script.

    IMPORTANT: Windows Bluetooth LE usually does NOT work from the default
    "Local System" service account. Pass -User / -Password (a normal Windows
    account that has paired/used the light) so the service runs in a context
    that can access the Bluetooth radio.

.PARAMETER Nssm
    Path to nssm.exe. Download from https://nssm.cc/download if you don't have
    it. Defaults to "nssm" (must be on PATH).

.PARAMETER Python
    Path to python.exe. Defaults to the "python" found on PATH.

.PARAMETER ServiceName
    Name of the Windows service. Default: NeewerBridge.

.PARAMETER User
    Windows account to run the service as (recommended for Bluetooth), e.g.
    ".\YourUser" or "DOMAIN\User".

.PARAMETER Password
    Password for -User.

.EXAMPLE
    .\install-service.ps1 -User ".\Harry" -Password "s3cret"
#>

param(
    [string]$Nssm = "nssm",
    [string]$Python = "python",
    [string]$ServiceName = "NeewerBridge",
    [string]$User,
    [string]$Password
)

$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$bridge = Join-Path $scriptDir "neewer_bridge.py"
$logDir = Join-Path $scriptDir "logs"

# Resolve python.exe to a full path so the service does not depend on PATH.
$pythonPath = (Get-Command $Python -ErrorAction Stop).Source

if (-not (Test-Path $bridge)) {
    throw "Cannot find neewer_bridge.py at $bridge"
}
if (-not (Test-Path (Join-Path $scriptDir "config.ini"))) {
    Write-Warning "config.ini not found - copy config.example.ini to config.ini and set the light address before starting the service."
}
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

Write-Host "Installing service '$ServiceName'..."
& $Nssm install $ServiceName $pythonPath $bridge
& $Nssm set $ServiceName AppDirectory $scriptDir
& $Nssm set $ServiceName Start SERVICE_AUTO_START
& $Nssm set $ServiceName AppStdout (Join-Path $logDir "bridge.out.log")
& $Nssm set $ServiceName AppStderr (Join-Path $logDir "bridge.err.log")
# Rotate logs at ~1 MB.
& $Nssm set $ServiceName AppRotateFiles 1
& $Nssm set $ServiceName AppRotateBytes 1048576
# Restart automatically after a 5s pause if the process exits.
& $Nssm set $ServiceName AppExit Default Restart
& $Nssm set $ServiceName AppRestartDelay 5000
& $Nssm set $ServiceName Description "Neewer BLE-to-HTTP bridge"

if ($User) {
    Write-Host "Configuring service to run as $User (needed for Bluetooth access)..."
    if (-not $Password) { throw "-Password is required when -User is set." }
    & $Nssm set $ServiceName ObjectName $User $Password
}

Write-Host "Starting service..."
& $Nssm start $ServiceName

Write-Host ""
Write-Host "Done. The bridge is installed as service '$ServiceName'."
Write-Host "Logs: $logDir"
Write-Host "Check status with:  $Nssm status $ServiceName"
