# Builds the two Windows deploy packages into <repo>\release\, each a folder and a zip:
#   sales-intelligence-frontend  the built web pages, web.config, install-frontend.ps1
#   sales-intelligence-backend   the API and worker, install-backend.ps1, setup-database.ps1
# Run from anywhere:
#   powershell -ExecutionPolicy Bypass -File infra\windows\build-release.ps1
# The front end is built with the VITE_FIREBASE_* values from frontend\.env.local (public settings
# that identify the Firebase project) and with the API address below. backend\.env is never included.
param(
    [string]$ApiOrigin = "https://salesintelligenceapi.creatingwow.in"
)
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$win = Join-Path $repo "infra\windows"
$release = Join-Path $repo "release"
$fe = Join-Path $release "sales-intelligence-frontend"
$be = Join-Path $release "sales-intelligence-backend"

if (Test-Path $release) { Remove-Item $release -Recurse -Force }
New-Item -ItemType Directory "$fe\site", $be | Out-Null

$commit = (git -C $repo rev-parse --short HEAD).Trim()
$dirty = if (git -C $repo status --porcelain) { "plus uncommitted changes" } else { "clean" }
$stamp = Get-Date -Format "yyyy-MM-dd HH:mm"

# Front end ------------------------------------------------------------------------------------
$env:VITE_API_ORIGIN = $ApiOrigin
Push-Location (Join-Path $repo "frontend")
try {
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "frontend build failed" }
} finally {
    Pop-Location
    Remove-Item Env:\VITE_API_ORIGIN
}
Copy-Item (Join-Path $repo "frontend\dist\*") "$fe\site" -Recurse
Copy-Item "$win\frontend\web.config" "$fe\site\web.config"
Copy-Item "$win\frontend\install-frontend.ps1", "$win\frontend\README.md" $fe
"Sales Intelligence front end`r`nBuilt: $stamp`r`nCommit: $commit ($dirty)`r`nAPI: $ApiOrigin" |
    Set-Content "$fe\VERSION.txt" -Encoding utf8

# Back end -------------------------------------------------------------------------------------
$b = Join-Path $repo "backend"
foreach ($d in @("app", "alembic")) {
    robocopy "$b\$d" "$be\$d" /E /XD __pycache__ /XF *.pyc /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "copying $d failed" }
}
Copy-Item "$b\pyproject.toml", "$b\requirements.txt", "$b\alembic.ini" $be
New-Item -ItemType Directory "$be\scripts", "$be\db" | Out-Null
foreach ($s in @("db_backup.py", "db_verify.py", "usage_report.py", "check_db.py", "check_jobs.py")) { Copy-Item "$b\scripts\$s" "$be\scripts" }
Copy-Item "$win\backend\db\*.sql" "$be\db"
foreach ($f in @("run-api.cmd", "run-worker.cmd", "run-worker-once.cmd", "run-monitor-once.cmd", "uvicorn-log.json", "env.template", "web.config", "install-backend.ps1", "setup-database.ps1", "README.md")) {
    Copy-Item "$win\backend\$f" $be
}
"Sales Intelligence back end`r`nBuilt: $stamp`r`nCommit: $commit ($dirty)" | Set-Content "$be\VERSION.txt" -Encoding utf8

# The server's final .env is shared separately, never inside a zip: copy it next to the packages in
# its own folder. The zips hold no passwords or keys (the database scripts read them from .env).
$prodEnv = Join-Path $repo "deploy-secrets\production.env"
if (Test-Path $prodEnv) {
    New-Item -ItemType Directory "$release\env-share-separately" | Out-Null
    Copy-Item $prodEnv "$release\env-share-separately\.env"
    Write-Host "Final .env written to release\env-share-separately\.env (share it privately, not with the zips)."
} else {
    Write-Warning "No deploy-secrets\production.env: run make-production-env.ps1 to create the server's .env."
}

# Zips for transfer: refuse to package anything that looks like a secret --------------------------
$leaks = Get-ChildItem $fe, $be -Recurse -File -Force | Where-Object { $_.Name -like ".env*" -or $_.Name -like "*.pem" -or $_.Name -like "*.key" }
if ($leaks) { throw "Secret-looking files in the packages: $($leaks.FullName -join ', ')" }
if (Test-Path $prodEnv) {
    foreach ($line in Get-Content $prodEnv | Where-Object { $_ -match "^[A-Z_]*(KEY|PASSWORD|_URL)=" }) {
        $value = ($line -split "=", 2)[1]
        if ($value -match "://[^:]+:([^@]+)@") { $value = $Matches[1] }   # just the password in a URL
        if ($value -like "PUT_*_HERE") { continue }                        # a placeholder, not a secret
        $found = Get-ChildItem $fe, $be -Recurse -File -Force | Select-String -Pattern $value -SimpleMatch -List -ErrorAction SilentlyContinue
        if ($value.Length -ge 12 -and $found) {
            throw "A value from production.env ($(($line -split '=')[0])) is inside a package."
        }
    }
}
Compress-Archive -Path "$fe\*" -DestinationPath "$fe.zip"
Compress-Archive -Path "$be\*" -DestinationPath "$be.zip"
Write-Host "Packages written to $release"
