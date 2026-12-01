# Installs (or updates) the Sales Intelligence back end on Windows Server: the API and the worker as
# background services, the database tables, the IIS site for the API hostname, and a daily backup.
# Run from this folder in an elevated PowerShell:
#   .\install-backend.ps1 -CertThumbprint <thumbprint of the HTTPS certificate>
# The first run creates .env from env.template and stops so it can be filled in; run it again after.
# Safe to run again for a new release: .env, .venv and logs are kept.
param(
    [Parameter(Mandatory = $true)][string]$CertThumbprint,
    [string]$HostName = "salesintelligenceapi.creatingwow.in",
    [string]$InstallPath = "C:\SalesIntelligence\backend",
    [string]$ApiSitePath = "C:\inetpub\sales-intelligence-api",
    [string]$ApiSiteName = "SalesIntelligenceApi",
    [string]$PgBin = "C:\Program Files\PostgreSQL\16\bin",
    [string]$BackupTime = "02:00"
)
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$services = @(
    @{ Name = "SalesIntelApi"; Cmd = "run-api.cmd"; Log = "api" },
    @{ Name = "SalesIntelWorker"; Cmd = "run-worker.cmd"; Log = "worker" }
)
$localService = "*S-1-5-19"   # NT AUTHORITY\LocalService, the account the services run as

function Write-Step($text) { Write-Host "`n== $text" -ForegroundColor Cyan }
function Read-EnvValue($file, $name) {
    $line = Get-Content $file | Where-Object { $_ -match "^\s*$name\s*=" } | Select-Object -First 1
    if ($line) { return ($line -replace "^\s*$name\s*=\s*", "").Trim() } else { return "" }
}
function Split-DbUrl($url) {
    if ($url -notmatch "^postgresql\+asyncpg://([^:]+):([^@]*)@([^:/]+)(?::(\d+))?/([^?]+)") {
        throw "Cannot read the database address: $url"
    }
    $port = if ($Matches[4]) { $Matches[4] } else { "5432" }
    return @{ User = $Matches[1]; Password = [Uri]::UnescapeDataString($Matches[2]); Host = $Matches[3]; Port = $port; Db = $Matches[5] }
}

# ---------------------------------------------------------------------------------------------
Write-Step "Checking prerequisites"
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python -or -not ((& python --version) -match "^Python 3\.12\.")) {
    throw "Python 3.12 must be installed for all users and on PATH ('python --version' should say 3.12)."
}
$psql = Join-Path $PgBin "psql.exe"
if (-not (Test-Path $psql)) { throw "PostgreSQL tools not found in $PgBin. Pass -PgBin." }
Import-Module WebAdministration
foreach ($module in @("RewriteModule", "ApplicationRequestRouting")) {
    if (-not (Get-WebGlobalModule -Name $module -ErrorAction SilentlyContinue)) {
        throw "The IIS module $module is not installed (URL Rewrite and Application Request Routing are both needed)."
    }
}
$thumb = $CertThumbprint.Replace(" ", "").ToUpper()
if (-not (Get-ChildItem Cert:\LocalMachine\My | Where-Object { $_.Thumbprint -eq $thumb })) {
    throw "No certificate with thumbprint $thumb in LocalMachine\My."
}
# Backups run pg_dump from PATH, so PostgreSQL's tools must be on the machine PATH.
$machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
if (($machinePath -split ";") -notcontains $PgBin) {
    [Environment]::SetEnvironmentVariable("Path", "$machinePath;$PgBin", "Machine")
    Write-Host "Added $PgBin to the machine PATH."
}
$env:Path = "$env:Path;$PgBin"

# ---------------------------------------------------------------------------------------------
Write-Step "Stopping the services if they are running"
foreach ($s in $services) {
    if (Get-Service $s.Name -ErrorAction SilentlyContinue) { Stop-Service $s.Name -Force }
    if (Get-ScheduledTask -TaskName $s.Name -ErrorAction SilentlyContinue) { Stop-ScheduledTask -TaskName $s.Name }
}

Write-Step "Copying the application to $InstallPath"
New-Item -ItemType Directory -Force $InstallPath, "$InstallPath\logs" | Out-Null
foreach ($dir in @("app", "alembic", "scripts", "db")) {
    robocopy (Join-Path $here $dir) (Join-Path $InstallPath $dir) /MIR /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "Copying $dir failed (robocopy code $LASTEXITCODE)." }
}
foreach ($file in @("pyproject.toml", "requirements.txt", "alembic.ini", "run-api.cmd", "run-worker.cmd", "run-worker-once.cmd", "run-monitor-once.cmd", "uvicorn-log.json", "env.template", "VERSION.txt")) {
    Copy-Item (Join-Path $here $file) $InstallPath -Force
}

$envFile = Join-Path $InstallPath ".env"
if (-not (Test-Path $envFile) -and (Test-Path (Join-Path $here ".env"))) {
    Copy-Item (Join-Path $here ".env") $envFile   # the package's final settings
}
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $InstallPath "env.template") $envFile
    Write-Host "`nCreated $envFile from the template." -ForegroundColor Yellow
    Write-Host "Fill in every CHANGE_ME and empty value (notepad `"$envFile`"), then run this script again." -ForegroundColor Yellow
    exit 1
}
if ((Get-Content $envFile -Raw) -match "CHANGE_ME") { throw "$envFile still contains CHANGE_ME. Fill it in first." }

Write-Step "Python environment and packages"
Push-Location $InstallPath
try {
    if (-not (Test-Path ".venv\Scripts\python.exe")) { & python -m venv .venv }
    $venvPy = Join-Path $InstallPath ".venv\Scripts\python.exe"
    & $venvPy -m pip install --upgrade pip --quiet
    & $venvPy -m pip install -r requirements.txt --quiet
    if ($LASTEXITCODE -ne 0) { throw "Installing the Python packages failed." }

    Write-Step "Database tables (migrations)"
    & $venvPy -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw "The database migration failed. Was setup-database.ps1 run, and is MIGRATION_DATABASE_URL right?" }

    Write-Step "Checking the application's database login"
    # Created by setup-database.ps1 (or db\04-app-login.sql), as the superuser.
    $app = Split-DbUrl (Read-EnvValue $envFile "DATABASE_URL")
    $env:PGPASSWORD = $app.Password
    $count = & $psql -U $app.User -h $app.Host -p $app.Port -d $app.Db -tAc "SELECT count(*) FROM organizations"
    $code = $LASTEXITCODE
    Remove-Item Env:\PGPASSWORD
    if ($code -ne 0) { throw "The login in DATABASE_URL ($($app.User)) cannot read the tables. Run setup-database.ps1 (or db\04-app-login.sql) and check the password." }
    Write-Host "$($app.User) can read the tables."
} finally { Pop-Location }

Write-Step "Folder permissions for the service account (LocalService)"
icacls $InstallPath /grant "$($localService):(OI)(CI)RX" /T /Q | Out-Null
icacls "$InstallPath\logs" /grant "$($localService):(OI)(CI)M" /T /Q | Out-Null

# ---------------------------------------------------------------------------------------------
$nssm = Get-Command nssm -ErrorAction SilentlyContinue
if (-not $nssm -and (Test-Path (Join-Path $here "nssm.exe"))) { $nssm = Get-Item (Join-Path $here "nssm.exe") }
if ($nssm) {
    Write-Step "Windows services (NSSM)"
    $nssmExe = if ($nssm.Source) { $nssm.Source } else { $nssm.FullName }
    $pgService = (Get-Service "postgresql*" | Select-Object -First 1).Name
    foreach ($s in $services) {
        if (-not (Get-Service $s.Name -ErrorAction SilentlyContinue)) {
            & $nssmExe install $s.Name (Join-Path $InstallPath $s.Cmd) | Out-Null
        }
        & $nssmExe set $s.Name Application (Join-Path $InstallPath $s.Cmd) | Out-Null
        & $nssmExe set $s.Name AppDirectory $InstallPath | Out-Null
        & $nssmExe set $s.Name Start SERVICE_AUTO_START | Out-Null
        if ($pgService) { & $nssmExe set $s.Name DependOnService $pgService | Out-Null }
        & $nssmExe set $s.Name AppStdout "$InstallPath\logs\$($s.Log).log" | Out-Null
        & $nssmExe set $s.Name AppStderr "$InstallPath\logs\$($s.Log).log" | Out-Null
        & $nssmExe set $s.Name AppRotateFiles 1 | Out-Null
        & $nssmExe set $s.Name AppRotateOnline 1 | Out-Null
        & $nssmExe set $s.Name AppRotateBytes 10485760 | Out-Null
        & sc.exe config $s.Name obj= "NT AUTHORITY\LocalService" password= "" | Out-Null
        Start-Service $s.Name
    }
} else {
    Write-Step "Background tasks (Task Scheduler; NSSM was not found)"
    $principal = New-ScheduledTaskPrincipal -UserId "NT AUTHORITY\LOCALSERVICE" -LogonType ServiceAccount
    $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 `
        -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    foreach ($s in $services) {
        $action = New-ScheduledTaskAction -Execute "cmd.exe" -WorkingDirectory $InstallPath `
            -Argument "/c `"$($s.Cmd) >> logs\$($s.Log).log 2>&1`""
        $trigger = New-ScheduledTaskTrigger -AtStartup
        Register-ScheduledTask -TaskName $s.Name -Action $action -Trigger $trigger -Principal $principal `
            -Settings $settings -Force | Out-Null
        Start-ScheduledTask -TaskName $s.Name
    }
}

# ---------------------------------------------------------------------------------------------
Write-Step "IIS site $ApiSiteName ($HostName) forwarding to the API"
Set-WebConfigurationProperty -PSPath "MACHINE/WEBROOT/APPHOST" -Filter "system.webServer/proxy" -Name "enabled" -Value "True"
Set-WebConfigurationProperty -PSPath "MACHINE/WEBROOT/APPHOST" -Filter "system.webServer/proxy" -Name "timeout" -Value "00:05:00"
New-Item -ItemType Directory -Force $ApiSitePath | Out-Null
Copy-Item (Join-Path $here "web.config") $ApiSitePath -Force
icacls $ApiSitePath /grant "IIS_IUSRS:(OI)(CI)RX" /T /Q | Out-Null
if (-not (Get-Website -Name $ApiSiteName)) {
    New-Website -Name $ApiSiteName -PhysicalPath $ApiSitePath -HostHeader $HostName -Port 443 -Ssl -SslFlags 1 | Out-Null
} elseif (-not (Get-WebBinding -Name $ApiSiteName -Protocol https -HostHeader $HostName)) {
    New-WebBinding -Name $ApiSiteName -Protocol https -Port 443 -HostHeader $HostName -SslFlags 1
}
$binding = Get-WebBinding -Name $ApiSiteName -Protocol https -HostHeader $HostName
try { $binding.RemoveSslCertificate() } catch { }
$binding.AddSslCertificate($thumb, "My")
Start-Website -Name $ApiSiteName -ErrorAction SilentlyContinue

# ---------------------------------------------------------------------------------------------
Write-Step "Daily database backup at $BackupTime"
$backupAction = New-ScheduledTaskAction -Execute "cmd.exe" -WorkingDirectory $InstallPath `
    -Argument "/c `".venv\Scripts\python.exe scripts\db_backup.py --local backup >> logs\backup.log 2>&1`""
$backupTrigger = New-ScheduledTaskTrigger -Daily -At $BackupTime
$backupPrincipal = New-ScheduledTaskPrincipal -UserId "NT AUTHORITY\LOCALSERVICE" -LogonType ServiceAccount
Register-ScheduledTask -TaskName "SalesIntelBackup" -Action $backupAction -Trigger $backupTrigger `
    -Principal $backupPrincipal -Force | Out-Null
Write-Host "Backups go to $InstallPath\logs\backups (newest 14 kept). Copy that folder off the server."

# ---------------------------------------------------------------------------------------------
Write-Step "Checking"
$ok = $false
for ($i = 0; $i -lt 20 -and -not $ok; $i++) {
    Start-Sleep -Seconds 3
    try { Invoke-RestMethod "http://127.0.0.1:8007/api/v1/health" -TimeoutSec 5 | Out-Null; $ok = $true } catch { }
}
if ($ok) { Write-Host "The API answers on this server." -ForegroundColor Green }
else { Write-Warning "The API did not answer on 127.0.0.1:8007. Look at $InstallPath\logs\api.log." }
try {
    Invoke-RestMethod "https://$HostName/api/v1/health" -TimeoutSec 15 | Out-Null
    Write-Host "https://$HostName/api/v1/health answers through IIS." -ForegroundColor Green
} catch {
    Write-Warning "https://$HostName/api/v1/health did not answer: $($_.Exception.Message). Check DNS, the certificate and the ARR proxy."
}
Write-Host "`nDone. Release: $(Get-Content (Join-Path $InstallPath 'VERSION.txt') -Raw)"
