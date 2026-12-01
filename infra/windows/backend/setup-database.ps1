# Sets up the Sales Intelligence database, start to finish, in one go. Run it from the backend folder
# (the one holding .env and the db folder), in PowerShell as administrator:
#   powershell -ExecutionPolicy Bypass -File .\setup-database.ps1
# Before running: open .env and replace PUT_OWNER_PASSWORD_HERE and PUT_APP_PASSWORD_HERE with two
# passwords you choose (letters and numbers only, at least 12 characters). The script sets up the
# database logins with exactly those passwords, so the application and the database always match.
# It asks for ONE password while running: the PostgreSQL superuser's (postgres). Safe to run again
# at any point: every step checks what already exists and skips or repairs it.
param(
    [string]$Psql = "",                  # full path to psql.exe; found automatically when empty
    [string]$Database = "sales_intel",
    [string]$Owner = "sales_intel",
    [string]$AppLogin = "sales_intel_app",
    [string]$Superuser = "postgres",
    [string]$PgHost = "localhost",
    [int]$Port = 5432,
    [Security.SecureString]$SuperuserPassword = $null   # only for unattended test runs; otherwise asked for
)
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot

function Say($text) { Write-Host "`n== $text" -ForegroundColor Cyan }
function Ok($text) { Write-Host "   OK: $text" -ForegroundColor Green }
function Fail($text) {
    Write-Host "`n   PROBLEM: $text" -ForegroundColor Red
    Write-Host "   Nothing after this point was changed. Fix it, then run this script again." -ForegroundColor Red
    $env:PGPASSWORD = $null
    exit 1
}
function Quote($text) { "'" + $text.Replace("'", "''") + "'" }

# Runs SQL and returns its output. -Text goes in through stdin (used for statements holding a
# password, so the password is never on a command line); -File runs a .sql file.
function Invoke-Sql {
    param([string]$Sql = "", [string]$File = "", [string]$Text = "", [string]$Db, [string]$User, [string]$Password, [string]$OnError)
    $env:PGPASSWORD = $Password
    $env:PGOPTIONS = "-c client_min_messages=warning"
    $common = @("-U", $User, "-h", $PgHost, "-p", "$Port", "-d", $Db, "-v", "ON_ERROR_STOP=1", "-X", "-q", "-t", "-A")
    if ($File) { $out = & $script:Psql @common -f $File }
    elseif ($Text) { $out = $Text | & $script:Psql @common }
    else { $out = & $script:Psql @common -c $Sql }
    $code = $LASTEXITCODE
    $env:PGPASSWORD = $null
    if ($code -ne 0) { Fail $OnError }
    return "$out".Trim()
}

# --- 0. What we need on this machine ----------------------------------------------------------
Say "Checking this folder and PostgreSQL"
if (-not $Psql) {
    $found = Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\psql.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName | Select-Object -Last 1
    if ($found) { $Psql = $found.FullName }
}
if (-not $Psql -or -not (Test-Path $Psql)) {
    Fail "psql.exe was not found under C:\Program Files\PostgreSQL. Run again with -Psql `"<full path to psql.exe>`"."
}
Ok "PostgreSQL tools: $Psql"

$envFile = Join-Path $here ".env"
if (-not (Test-Path $envFile)) {
    Fail "No .env file in $here. The settings file must be in this folder and named exactly .env (not env, not .env.txt)."
}
$envText = Get-Content $envFile -Raw
if ($envText -notmatch "(?m)^MIGRATION_DATABASE_URL=postgresql\+asyncpg://${Owner}:([^@\s]+)@") {
    Fail ".env has no MIGRATION_DATABASE_URL for the login '$Owner'."
}
$ownerPw = [Uri]::UnescapeDataString($Matches[1])
if ($envText -notmatch "(?m)^DATABASE_URL=postgresql\+asyncpg://${AppLogin}:([^@\s]+)@") {
    Fail ".env has no DATABASE_URL for the login '$AppLogin'."
}
$appPw = [Uri]::UnescapeDataString($Matches[1])
if ($ownerPw -like "PUT_*_HERE" -or $appPw -like "PUT_*_HERE") {
    Fail "The .env still has the placeholder passwords. Open it (notepad .env), replace PUT_OWNER_PASSWORD_HERE and PUT_APP_PASSWORD_HERE with two passwords you choose, save, and run this again."
}
foreach ($pair in @(@("owner (MIGRATION_DATABASE_URL)", $ownerPw), @("application (DATABASE_URL)", $appPw))) {
    if ($pair[1] -notmatch "^[A-Za-z0-9]{12,}$") {
        Fail "The $($pair[0]) password in .env must be letters and numbers only, at least 12 characters. Change it in .env and run this again."
    }
}
if ($ownerPw -eq $appPw) { Fail "The two passwords in .env are the same. Use two different passwords." }
Ok "Read the two database passwords from .env"

$schemaFile = Join-Path $here "db\03-schema.sql"
if (-not (Test-Path $schemaFile)) { Fail "db\03-schema.sql is missing from $here." }

$secure = if ($SuperuserPassword) { $SuperuserPassword } else { Read-Host "`nEnter the password of the PostgreSQL user '$Superuser'" -AsSecureString }
$suPw = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))

function Su([string]$Sql, [string]$Db = "postgres", [string]$OnError = "A database command failed.") {
    Invoke-Sql -Sql $Sql -Db $Db -User $Superuser -Password $suPw -OnError $OnError
}

# --- 1. Can we log in as the superuser? -------------------------------------------------------
Say "1/8  Logging in as '$Superuser'"
Su "SELECT 1" -OnError "Could not log in as '$Superuser'. The password is probably wrong; run the script again." | Out-Null
Ok "Logged in"

# --- 2. Is pgvector installed? ----------------------------------------------------------------
Say "2/8  Checking pgvector (the 'vector' extension)"
$vector = Su "SELECT default_version FROM pg_available_extensions WHERE name = 'vector'"
if (-not $vector) {
    Fail "pgvector is not installed for this PostgreSQL. Install it first (README.md, section 'pgvector'), then run this script again."
}
$major, $minor = $vector.Split(".")[0..1] | ForEach-Object { [int]$_ }
if ($major -eq 0 -and $minor -lt 5) { Fail "pgvector $vector is too old; version 0.5 or newer is needed." }
Ok "pgvector $vector is installed"

# --- 3. The owner login -----------------------------------------------------------------------
Say "3/8  Owner login '$Owner'"
if (Su "SELECT 1 FROM pg_roles WHERE rolname = '$Owner'") {
    Invoke-Sql -Text "ALTER ROLE $Owner WITH LOGIN PASSWORD $(Quote $ownerPw);" -Db "postgres" -User $Superuser -Password $suPw -OnError "Could not update the login '$Owner'." | Out-Null
    Ok "Already existed; password set to the one in .env"
} else {
    Invoke-Sql -Text "CREATE ROLE $Owner LOGIN PASSWORD $(Quote $ownerPw);" -Db "postgres" -User $Superuser -Password $suPw -OnError "Could not create the login '$Owner'." | Out-Null
    Ok "Created, with the password from .env"
}

# --- 4. The database --------------------------------------------------------------------------
Say "4/8  Database '$Database'"
if (Su "SELECT 1 FROM pg_database WHERE datname = '$Database'") {
    Su "ALTER DATABASE $Database OWNER TO $Owner" -OnError "Could not make '$Owner' the owner of '$Database'." | Out-Null
    Ok "Already existed; owner set to '$Owner'"
} else {
    Su "CREATE DATABASE $Database OWNER $Owner ENCODING 'UTF8' TEMPLATE template0" -OnError "Could not create the database '$Database'." | Out-Null
    Ok "Created, owned by '$Owner'"
}
Su "ALTER SCHEMA public OWNER TO $Owner" $Database "Could not give '$Owner' the public schema." | Out-Null
Ok "'$Owner' owns the public schema"

# --- 5. Extensions ----------------------------------------------------------------------------
Say "5/8  Extensions (vector, pg_trgm, pg_stat_statements)"
foreach ($ext in @("vector", "pg_trgm", "pg_stat_statements")) {
    Su "CREATE EXTENSION IF NOT EXISTS $ext" $Database "Could not add the extension '$ext'." | Out-Null
}
$preload = Su "SHOW shared_preload_libraries"
if (($preload -split "\s*,\s*") -contains "pg_stat_statements") {
    Ok "Extensions ready"
} else {
    $new = if ($preload) { "$preload, pg_stat_statements" } else { "pg_stat_statements" }
    Su "ALTER SYSTEM SET shared_preload_libraries = '$new'" -OnError "Could not change shared_preload_libraries." | Out-Null
    $service = Get-Service "postgresql*" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($service) {
        Write-Host "   Restarting $($service.Name) to finish this step..."
        Restart-Service $service.Name
        $up = $false
        for ($i = 0; $i -lt 30 -and -not $up; $i++) {
            Start-Sleep -Seconds 1
            $env:PGPASSWORD = $suPw
            & $Psql -U $Superuser -h $PgHost -p $Port -d postgres -X -q -t -A -c "SELECT 1" 2>$null | Out-Null
            $up = ($LASTEXITCODE -eq 0)
            $env:PGPASSWORD = $null
        }
        if (-not $up) { Fail "PostgreSQL did not come back after the restart. Check the service in services.msc." }
        Ok "Extensions ready (PostgreSQL restarted)"
    } else {
        Write-Host "   NOTE: restart the PostgreSQL service once yourself (services.msc) to finish this step." -ForegroundColor Yellow
    }
}

# --- 6. Tables --------------------------------------------------------------------------------
Say "6/8  Tables"
$ours = Su "SELECT to_regclass('public.alembic_version') IS NOT NULL" $Database
if ($ours -eq "t") {
    Ok "Already created earlier; skipped"
} else {
    $count = [int](Su "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'" $Database)
    if ($count -gt 0) {
        Fail "The database '$Database' already holds $count tables that are not ours. It must be empty: ask for a fresh, empty database."
    }
    Invoke-Sql -File $schemaFile -Db $Database -User $Owner -Password $ownerPw -OnError "Creating the tables failed (see the message above)." | Out-Null
    Ok "Created all tables"
}

# --- 7. The application's login ---------------------------------------------------------------
Say "7/8  Application login '$AppLogin' (can read and write data, cannot change tables)"
if (-not (Su "SELECT 1 FROM pg_roles WHERE rolname = '$AppLogin'")) {
    Su "CREATE ROLE $AppLogin LOGIN" -OnError "Could not create the login '$AppLogin'." | Out-Null
}
Invoke-Sql -Text "ALTER ROLE $AppLogin WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD $(Quote $appPw);" -Db "postgres" -User $Superuser -Password $suPw -OnError "Could not set the password of '$AppLogin'." | Out-Null
foreach ($sql in @(
    "GRANT CONNECT ON DATABASE $Database TO $AppLogin",
    "GRANT USAGE ON SCHEMA public TO $AppLogin",
    "REVOKE CREATE ON SCHEMA public FROM PUBLIC",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO $AppLogin",
    "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO $AppLogin",
    "ALTER DEFAULT PRIVILEGES FOR ROLE $Owner IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO $AppLogin",
    "ALTER DEFAULT PRIVILEGES FOR ROLE $Owner IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO $AppLogin"
)) { Su $sql $Database "Could not give '$AppLogin' its access." | Out-Null }
Ok "Ready, with the password from .env"

# --- 8. Final check: log in exactly as the application will -----------------------------------
Say "8/8  Final check, logging in as the application"
$orgs = Invoke-Sql -Sql "SELECT count(*) FROM organizations" -Db $Database -User $AppLogin -Password $appPw `
    -OnError "The application login could not read the tables."
if ($orgs -ne "1") { Fail "Expected 1 starting row in organizations, found '$orgs'." }
Ok "The application can log in and read its data"

$suPw = $null
Write-Host "`nDatabase setup is complete. Next: install the Python packages and start the API and the worker." -ForegroundColor Green
