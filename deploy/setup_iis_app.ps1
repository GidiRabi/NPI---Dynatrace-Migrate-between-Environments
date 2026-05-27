<#
.SYNOPSIS
    Provision the /NPI sub-application under an existing IIS site that already
    handles dynaautomation.mehmail.loc.

.PARAMETER ParentSite
    IIS site name that already hosts dynaautomation.mehmail.loc. Find it with:
      Get-Website | Where-Object { $_.Bindings.Collection.bindingInformation -match 'dynaautomation' }

.PARAMETER AppPool
    Name of the IIS App Pool to use. Defaults to "NPIPool" (created if missing).

.PARAMETER PhysicalPath
    The folder containing web.config to mount as /NPI. Defaults to C:\NPI_New\deploy\iis-root.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\setup_iis_app.ps1 -ParentSite "Default Web Site"
#>

[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string] $ParentSite,
    [string] $AppPool      = "NPIPool",
    [string] $PhysicalPath = "C:\NPI_New\deploy\iis-root"
)

$ErrorActionPreference = "Stop"

if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole("Administrators")) {
    throw "Must run as Administrator."
}

Import-Module WebAdministration

if (-not (Test-Path "IIS:\AppPools\$AppPool")) {
    Write-Host "[pool] creating $AppPool"
    New-WebAppPool -Name $AppPool | Out-Null
}
Set-ItemProperty "IIS:\AppPools\$AppPool" -Name managedRuntimeVersion -Value ""
Set-ItemProperty "IIS:\AppPools\$AppPool" -Name startMode -Value AlwaysRunning
Set-ItemProperty "IIS:\AppPools\$AppPool" -Name autoStart -Value $true

if (-not (Test-Path $PhysicalPath)) {
    throw "PhysicalPath does not exist: $PhysicalPath"
}

$appPath = "IIS:\Sites\$ParentSite\NPI"
if (Test-Path $appPath) {
    Write-Host "[app] /NPI already exists under '$ParentSite' -- updating"
    Set-ItemProperty $appPath -Name physicalPath -Value $PhysicalPath
    Set-ItemProperty $appPath -Name applicationPool -Value $AppPool
} else {
    Write-Host "[app] creating /NPI -> $PhysicalPath under '$ParentSite'"
    New-WebApplication -Site $ParentSite -Name "NPI" `
        -PhysicalPath $PhysicalPath -ApplicationPool $AppPool | Out-Null
}

# Make sure ARR proxy is enabled globally (NPI is reverse-proxied via ARR).
try {
    Set-WebConfigurationProperty -PSPath "MACHINE/WEBROOT/APPHOST" `
        -Filter "system.webServer/proxy" -Name "enabled" -Value $true
    Set-WebConfigurationProperty -PSPath "MACHINE/WEBROOT/APPHOST" `
        -Filter "system.webServer/proxy" -Name "preserveHostHeader" -Value $true
    Write-Host "[arr] global proxy enabled"
} catch {
    Write-Warning "Failed to enable ARR proxy globally: $_  -- open IIS Manager and tick 'Enable proxy' under Application Request Routing Cache."
}

Restart-WebAppPool -Name $AppPool
Write-Host ""
Write-Host "Done. Try:  https://dynaautomation.mehmail.loc/NPI"
