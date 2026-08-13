<#
.SYNOPSIS
    Install the Neewer bridge as a background Scheduled Task (no NSSM needed).

.DESCRIPTION
    Registers a Scheduled Task that starts the bridge automatically when you log
    on, runs it hidden in the background, and restarts it if it stops. The task
    runs inside your user session, which is where Windows Bluetooth LE works
    reliably (a Bluetooth radio is generally NOT accessible to session-0 / Local
    System services).

    Because the task runs at logon, the PC must log in automatically (or have
    someone logged in) for the bridge to be available. Configure a log file in
    config.ini ([logging] file = logs\bridge.log) so you can see its output.

.PARAMETER Exe
    Path to neewer-bridge.exe. If omitted, the task runs the Python script
    (neewer_bridge.py) with -Python instead.

.PARAMETER Python
    Path to python.exe (used only when -Exe is not given). Defaults to "python".

.PARAMETER TaskName
    Name of the Scheduled Task. Default: NeewerBridge.

.EXAMPLE
    .\install-task.ps1 -Exe "C:\NeewerBridge\neewer-bridge.exe"

.EXAMPLE
    .\install-task.ps1   # run the Python script instead of an exe
#>

param(
    [string]$Exe,
    [string]$Python = "python",
    [string]$TaskName = "NeewerBridge"
)

$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition

if ($Exe) {
    $exePath = (Resolve-Path $Exe -ErrorAction Stop).Path
    $appDir = Split-Path -Parent $exePath
    $action = New-ScheduledTaskAction -Execute $exePath -WorkingDirectory $appDir
}
else {
    $bridge = Join-Path $scriptDir "neewer_bridge.py"
    if (-not (Test-Path $bridge)) { throw "Cannot find neewer_bridge.py at $bridge" }
    $pythonPath = (Get-Command $Python -ErrorAction Stop).Source
    $appDir = $scriptDir
    # Launch through pythonw.exe if available so no console window appears.
    $pythonw = Join-Path (Split-Path -Parent $pythonPath) "pythonw.exe"
    $exe = if (Test-Path $pythonw) { $pythonw } else { $pythonPath }
    $action = New-ScheduledTaskAction -Execute $exe -Argument "`"$bridge`"" -WorkingDirectory $appDir
}

if (-not (Test-Path (Join-Path $appDir "config.ini"))) {
    Write-Warning "config.ini not found in $appDir - copy config.example.ini to config.ini and set the light address first. Also set [logging] file = logs\bridge.log so the background task produces logs."
}

$trigger = New-ScheduledTaskTrigger -AtLogOn
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -Hidden

Write-Host "Registering scheduled task '$TaskName'..."
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null

Write-Host "Starting task now..."
Start-ScheduledTask -TaskName $TaskName

Write-Host ""
Write-Host "Done. The bridge will start automatically at logon."
Write-Host "Manage it with:"
Write-Host "  Get-ScheduledTask -TaskName $TaskName"
Write-Host "  Stop-ScheduledTask -TaskName $TaskName"
Write-Host "  .\uninstall-task.ps1 -TaskName $TaskName"
