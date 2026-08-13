<#
.SYNOPSIS
    Stop and remove the Neewer bridge Windows service.

.PARAMETER Nssm
    Path to nssm.exe. Defaults to "nssm" (must be on PATH).

.PARAMETER ServiceName
    Name of the service to remove. Default: NeewerBridge.

.EXAMPLE
    .\uninstall-service.ps1
#>

param(
    [string]$Nssm = "nssm",
    [string]$ServiceName = "NeewerBridge"
)

$ErrorActionPreference = "Stop"

Write-Host "Stopping service '$ServiceName'..."
& $Nssm stop $ServiceName

Write-Host "Removing service '$ServiceName'..."
& $Nssm remove $ServiceName confirm

Write-Host "Done."
