<#
.SYNOPSIS
    Stop and remove the Neewer bridge Scheduled Task.

.PARAMETER TaskName
    Name of the task to remove. Default: NeewerBridge.

.EXAMPLE
    .\uninstall-task.ps1
#>

param(
    [string]$TaskName = "NeewerBridge"
)

$ErrorActionPreference = "Stop"

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Write-Host "Stopping task '$TaskName'..."
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Write-Host "Removing task '$TaskName'..."
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Done."
}
else {
    Write-Host "No scheduled task named '$TaskName' found."
}
