# Regenerates infra\windows\backend\db\03-schema.sql: the whole database schema as plain SQL, for a server
# team that prefers to create the tables by hand (psql or a SQL tool) instead of running migrations.
# Run after any new migration, before build-release.ps1. Needs the local Postgres container running.
#   powershell -ExecutionPolicy Bypass -File infra\windows\export-schema.ps1
# It builds the schema in a throwaway database on the local server, dumps it, and drops it again.
# The working database is never touched.
param(
    [string]$Container = "infra-postgres-pgvector-1",
    [string]$Owner = "sales_intel",
    [string]$OwnerPassword = "sales_intel",
    [int]$Port = 5435
)
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$scratch = "sales_intel_schema_export"
$out = Join-Path $PSScriptRoot "backend\db\03-schema.sql"

docker exec $Container psql -U $Owner -d postgres -c "DROP DATABASE IF EXISTS $scratch WITH (FORCE)" | Out-Null
docker exec $Container psql -U $Owner -d postgres -c "CREATE DATABASE $scratch" | Out-Null
try {
    # Both URLs are set, so the developer's backend\.env (which alembic would otherwise read) is overridden.
    $url = "postgresql+asyncpg://${Owner}:${OwnerPassword}@localhost:$Port/$scratch"
    $env:DATABASE_URL = $url
    $env:MIGRATION_DATABASE_URL = $url
    Push-Location (Join-Path $repo "backend")
    try {
        & .venv\Scripts\python.exe -m alembic upgrade head
        if ($LASTEXITCODE -ne 0) { throw "alembic upgrade failed" }
    } finally {
        Pop-Location
        Remove-Item Env:\DATABASE_URL, Env:\MIGRATION_DATABASE_URL
    }
    $version = (docker exec $Container psql -U $Owner -d $scratch -tAc "SELECT version_num FROM alembic_version").Trim()
    $orgs = docker exec $Container psql -U $Owner -d $scratch -tAc "SELECT count(*) FROM organizations"
    if ($orgs.Trim() -ne "1") { throw "expected the one seeded organization, found $orgs" }
    $dump = docker exec $Container pg_dump -U $Owner -d $scratch --schema-only --no-owner --no-privileges
    if ($LASTEXITCODE -ne 0) { throw "pg_dump failed" }
} finally {
    docker exec $Container psql -U $Owner -d postgres -c "DROP DATABASE IF EXISTS $scratch WITH (FORCE)" | Out-Null
}

# Extensions are created by 02-extensions.sql as the superuser; their lines (and psql-17-only
# \restrict markers) are removed so the file runs as the owner, in psql 16 or any SQL tool.
$body = $dump | Where-Object {
    $_ -notmatch '^\\(un)?restrict ' -and
    $_ -notmatch '^CREATE EXTENSION ' -and
    $_ -notmatch '^COMMENT ON EXTENSION '
}
$header = @"
-- Sales Intelligence: the complete database schema (tables, indexes, constraints), as plain SQL.
-- Generated $(Get-Date -Format 'yyyy-MM-dd') from the migrations, up to revision $version.
--
-- Run as the owner login (sales_intel), connected to the sales_intel database, AFTER
-- 01-create-role-and-database.sql and 02-extensions.sql. Run it once, on an empty database.
-- It records revision $version, so later releases update the tables with
-- "python -m alembic upgrade head" (install-backend.ps1 does this).
--
-- This file and the migrations produce the same schema; use one or the other, not both.

BEGIN;
"@
$footer = @"

-- The one row the migrations seed: the default organization every record belongs to.
INSERT INTO public.organizations (id, name, created_at)
VALUES ('00000000-0000-0000-0000-000000000001', 'Internal', now());

-- Marks the schema as up to date for the migration tool.
INSERT INTO public.alembic_version (version_num) VALUES ('$version');

COMMIT;
"@
(@($header) + $body + @($footer)) | Set-Content $out -Encoding utf8
Write-Host "Wrote $out (revision $version)"
