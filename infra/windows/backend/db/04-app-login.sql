-- Sales Intelligence, database step 4 of 4: the restricted login the running application uses.
-- Run as the PostgreSQL superuser (postgres), connected to the "sales_intel" database. It can run
-- before or after the tables exist: tables the owner creates later are granted automatically.
-- The password is not in this file: psql passes it in from .env (DATABASE_URL), e.g.
--   psql -U postgres -h localhost -d sales_intel -v app_password=<from .env> -f db\04-app-login.sql
-- (the deployment steps do this).
-- sales_intel_app can read and write rows but cannot create, change or drop tables. Safe to run again
-- (for example to change the password). setup-database.ps1 does the same thing.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sales_intel_app') THEN
        CREATE ROLE sales_intel_app LOGIN;
    END IF;
END $$;

ALTER ROLE sales_intel_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'app_password';

GRANT CONNECT ON DATABASE sales_intel TO sales_intel_app;
GRANT USAGE ON SCHEMA public TO sales_intel_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- Everything that exists now...
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO sales_intel_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO sales_intel_app;

-- ...and every table or sequence the owner's later updates create.
ALTER DEFAULT PRIVILEGES FOR ROLE sales_intel IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO sales_intel_app;
ALTER DEFAULT PRIVILEGES FOR ROLE sales_intel IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO sales_intel_app;
