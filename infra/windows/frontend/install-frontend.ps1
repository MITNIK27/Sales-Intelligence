# Installs (or updates) the Sales Intelligence front end as an IIS website.
# Run from this folder in an elevated PowerShell:
#   .\install-frontend.ps1 -CertThumbprint <thumbprint of the HTTPS certificate>
# Safe to run again for a new release: it replaces the site's files and keeps the site settings.
param(
    [Parameter(Mandatory = $true)][string]$CertThumbprint,
    [string]$HostName = "salesintelligence.creatingwow.in",
    [string]$SitePath = "C:\inetpub\sales-intelligence",
    [string]$SiteName = "SalesIntelligence"
)
$ErrorActionPreference = "Stop"
Import-Module WebAdministration

function Write-Step($text) { Write-Host "`n== $text" -ForegroundColor Cyan }

Write-Step "Checking IIS"
if (-not (Get-WebGlobalModule -Name "RewriteModule" -ErrorAction SilentlyContinue)) {
    throw "The IIS URL Rewrite module is not installed. Install it, then run this again."
}
$thumb = $CertThumbprint.Replace(" ", "").ToUpper()
if (-not (Get-ChildItem Cert:\LocalMachine\My | Where-Object { $_.Thumbprint -eq $thumb })) {
    throw "No certificate with thumbprint $thumb in LocalMachine\My."
}

Write-Step "Copying the site files to $SitePath"
New-Item -ItemType Directory -Force $SitePath | Out-Null
robocopy (Join-Path $PSScriptRoot "site") $SitePath /MIR /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Copying the site files failed (robocopy code $LASTEXITCODE)." }
icacls $SitePath /grant "IIS_IUSRS:(OI)(CI)RX" /T /Q | Out-Null

Write-Step "Creating or updating the IIS site $SiteName ($HostName)"
if (-not (Get-Website -Name $SiteName)) {
    New-Website -Name $SiteName -PhysicalPath $SitePath -HostHeader $HostName -Port 443 -Ssl -SslFlags 1 | Out-Null
} else {
    Set-ItemProperty "IIS:\Sites\$SiteName" -Name physicalPath -Value $SitePath
    if (-not (Get-WebBinding -Name $SiteName -Protocol https -HostHeader $HostName)) {
        New-WebBinding -Name $SiteName -Protocol https -Port 443 -HostHeader $HostName -SslFlags 1
    }
}
$binding = Get-WebBinding -Name $SiteName -Protocol https -HostHeader $HostName
try { $binding.RemoveSslCertificate() } catch { }
$binding.AddSslCertificate($thumb, "My")
Start-Website -Name $SiteName -ErrorAction SilentlyContinue

Write-Step "Checking"
try {
    $r = Invoke-WebRequest "https://$HostName/" -UseBasicParsing -TimeoutSec 15
    Write-Host "https://$HostName/ answered $($r.StatusCode)." -ForegroundColor Green
} catch {
    Write-Warning "https://$HostName/ did not answer from this server: $($_.Exception.Message). Check DNS for $HostName and the certificate."
}
Write-Host "`nDone. Release: $(Get-Content (Join-Path $PSScriptRoot 'VERSION.txt') -Raw)"
