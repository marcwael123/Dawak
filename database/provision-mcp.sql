\set ON_ERROR_STOP on
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';
SET LOCAL search_path = pg_catalog, public;
CREATE SCHEMA IF NOT EXISTS dawak_mcp;
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_namespace
               WHERE nspname = 'dawak_mcp' AND nspowner <> current_user::regrole) THEN
        RAISE EXCEPTION 'The Dawak MCP schema must be owned by the migration operator';
    END IF;
END $$;
REVOKE ALL ON SCHEMA dawak_mcp FROM PUBLIC, dawak_app;
CREATE TABLE IF NOT EXISTS dawak_mcp.reservation_requests (
    patient_id bigint NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    request_key varchar(80) NOT NULL,
    reservation_id bigint NOT NULL UNIQUE REFERENCES public.reservations(id) ON DELETE CASCADE,
    PRIMARY KEY (patient_id, request_key)
);
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_class WHERE oid = 'dawak_mcp.reservation_requests'::regclass
               AND (relkind <> 'r' OR relowner <> current_user::regrole)) THEN
        RAISE EXCEPTION 'The Dawak MCP ledger must be a table owned by the migration operator';
    END IF;
END $$;
REVOKE ALL ON dawak_mcp.reservation_requests FROM PUBLIC, dawak_app;
GRANT USAGE ON SCHEMA dawak_mcp TO dawak_app;
GRANT SELECT, INSERT ON dawak_mcp.reservation_requests TO dawak_app;
COMMIT;
