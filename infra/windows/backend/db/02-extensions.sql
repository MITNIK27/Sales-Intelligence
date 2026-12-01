-- Sales Intelligence, database step 2 of 4: the extensions the application needs.
-- Run as the PostgreSQL superuser (postgres), connected to the "sales_intel" database.
--
-- vector              pgvector: stores and searches the meaning of document passages (required;
--                     it must be installed on the server first, see README.md, "pgvector")
-- pg_trgm             fuzzy matching of company names (required)
-- pg_stat_statements  statistics on slow queries, for whoever maintains the system

-- Check first that pgvector is installed on the server. This must return one row:
SELECT name, default_version FROM pg_available_extensions WHERE name = 'vector';

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

-- pg_stat_statements also has to be preloaded. Check the current setting first:
SHOW shared_preload_libraries;
-- If it is empty, run the line below. If it already lists something, keep that and add
-- pg_stat_statements to it, for example 'existing_library, pg_stat_statements'.
ALTER SYSTEM SET shared_preload_libraries = 'pg_stat_statements';
-- Then restart the PostgreSQL service for it to take effect (PowerShell: Restart-Service postgresql-x64-16).
