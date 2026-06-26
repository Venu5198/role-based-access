-- PostgreSQL initialization script
-- Run on first startup via docker-entrypoint-initdb.d

-- Revoke dangerous privileges from public
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT ALL ON SCHEMA public TO sms_user;

-- Enable pgcrypto for gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Ensure audit_logs cannot be deleted by the application user
-- (Applied after Alembic creates the table via a post-migration hook)
