-- Sales Intelligence, database step 1 of 4: the owner login and the database.
-- Run as the PostgreSQL superuser (postgres), connected to the "postgres" database.
-- The password is not in this file: psql passes it in from .env (MIGRATION_DATABASE_URL), e.g.
--   psql -U postgres -h localhost -d postgres -v owner_password=<from .env> -f db\01-create-role-and-database.sql
-- (the deployment steps do this). Run with psql -f: CREATE DATABASE cannot run inside a transaction.

CREATE ROLE sales_intel LOGIN PASSWORD :'owner_password';

CREATE DATABASE sales_intel OWNER sales_intel ENCODING 'UTF8';
