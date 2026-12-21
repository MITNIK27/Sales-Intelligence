# Creates deploy-secrets\production.env once: the server's .env, built from the developer's working
# backend\.env (same keys, models and feature settings) with the server parts replaced: database
# addresses (passwords left as placeholders for the server team), ENV, LOG_LEVEL, CORS and API docs.
# deploy-secrets\ is git-ignored. If the file exists it is kept; pass -Force to rebuild it.
#   powershell -ExecutionPolicy Bypass -File infra\windows\make-production-env.ps1
param(
    [string]$FrontendOrigin = "https://salesintelligence.creatingwow.in",
    [switch]$Force
)
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$dir = Join-Path $repo "deploy-secrets"
$out = Join-Path $dir "production.env"
if ((Test-Path $out) -and -not $Force) { Write-Host "Kept existing $out"; exit 0 }

# Replaced with server values, or dropped (SECRET_KEY is not read by the application).
# DRIVE_TOKEN_KEY gets a fresh key of the server's own: it encrypts people's kept Google Drive
# permissions, and the server's must never be the same as a developer machine's.
$replaced = @("DATABASE_URL", "MIGRATION_DATABASE_URL", "DB_SSL_MODE", "ENV", "LOG_LEVEL", "CORS_ALLOWED_ORIGINS", "API_DOCS_ENABLED", "SECRET_KEY", "DRIVE_TOKEN_KEY")
$kept = Get-Content (Join-Path $repo "backend\.env") | Where-Object {
    $_ -match "^\s*[A-Z_]+\s*=" -and ($replaced -notcontains ($_ -split "=", 2)[0].Trim())
}
# A Fernet key: 32 random bytes, URL-safe base64.
$keyBytes = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($keyBytes)
$driveTokenKey = [Convert]::ToBase64String($keyBytes).Replace("+", "-").Replace("/", "_")
# The database passwords are the server team's to choose: the file carries placeholders, which they
# replace before running setup-database.ps1 (it refuses to run while a placeholder is left).
$lines = @(
    "# Sales Intelligence server settings. Place in the backend folder, named exactly .env.",
    "# Holds keys: share only privately, never in a ticket or chat.",
    "ENV=production",
    "LOG_LEVEL=INFO",
    "# Choose two database passwords: letters and numbers only, at least 12 characters, different from each other.",
    "# Replace PUT_OWNER_PASSWORD_HERE and PUT_APP_PASSWORD_HERE below with them. Nothing else in this file changes.",
    "DATABASE_URL=postgresql+asyncpg://sales_intel_app:PUT_APP_PASSWORD_HERE@localhost:5432/sales_intel",
    "MIGRATION_DATABASE_URL=postgresql+asyncpg://sales_intel:PUT_OWNER_PASSWORD_HERE@localhost:5432/sales_intel",
    "DB_SSL_MODE=disable",
    "CORS_ALLOWED_ORIGINS=$FrontendOrigin",
    "API_DOCS_ENABLED=false",
    "DRIVE_TOKEN_KEY=$driveTokenKey",
    ""
) + $kept
New-Item -ItemType Directory -Force $dir | Out-Null
$lines | Set-Content $out -Encoding ascii
Write-Host "Wrote $out with database password placeholders and $($kept.Count) settings from backend\.env"
