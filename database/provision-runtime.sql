-- Run with psql as the database/schema operator in the Dawak database.
-- Supply the runtime password separately using interactive psql \password dawak_app.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path TO pg_catalog, public;

DO $provision$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'dawak_app') THEN
        CREATE ROLE dawak_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
    END IF;
    IF EXISTS (
        SELECT FROM pg_roles WHERE rolname = 'dawak_app'
          AND (NOT rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolinherit OR rolreplication OR rolbypassrls)
    ) OR EXISTS (
        SELECT FROM pg_auth_members WHERE member = 'dawak_app'::regrole
    ) OR EXISTS (
        SELECT FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relowner = 'dawak_app'::regrole
    ) OR EXISTS (
        SELECT FROM pg_database WHERE datname = current_database() AND datdba = 'dawak_app'::regrole
    ) OR EXISTS (
        SELECT FROM pg_namespace WHERE nspname = 'public' AND nspowner = 'dawak_app'::regrole
    ) THEN
        RAISE EXCEPTION 'dawak_app already exists with unexpected attributes, memberships, or ownership';
    END IF;
    IF EXISTS (
        SELECT FROM pg_policies WHERE schemaname = 'public' AND tablename = 'users'
          AND policyname NOT IN ('dawak_runtime_read', 'dawak_runtime_register')
    ) THEN
        RAISE EXCEPTION 'Unexpected users policy. Review it with the database operator before provisioning.';
    END IF;
END
$provision$;

-- PUBLIC has TEMP by default. Keep schema creation and temporary DDL with operators.
REVOKE CREATE, TEMPORARY ON DATABASE :"DBNAME" FROM PUBLIC, dawak_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC, dawak_app;
GRANT CONNECT ON DATABASE :"DBNAME" TO dawak_app;
GRANT USAGE ON SCHEMA public TO dawak_app;

REVOKE ALL ON public.users, public.pharmacies, public.pharmacy_documents,
    public.medications, public.inventory_listings, public.reservations FROM PUBLIC, dawak_app;

-- Remove any old column-level grants on the application tables, too.
DO $columns$
DECLARE entry record;
BEGIN
    FOR entry IN
        SELECT table_name, string_agg(quote_ident(column_name), ', ') AS names
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name IN (
            'users', 'pharmacies', 'pharmacy_documents', 'medications', 'inventory_listings', 'reservations'
        )
        GROUP BY table_name
    LOOP
        EXECUTE format('REVOKE ALL PRIVILEGES (%s) ON public.%I FROM PUBLIC, dawak_app',
                       entry.names, entry.table_name);
    END LOOP;
END
$columns$;

GRANT SELECT ON public.users, public.pharmacies, public.pharmacy_documents,
    public.medications, public.inventory_listings, public.reservations TO dawak_app;

GRANT INSERT (full_name, email, password_hash, phone, role) ON public.users TO dawak_app;
GRANT INSERT (user_id, name, address, area, phone, status), UPDATE (status)
    ON public.pharmacies TO dawak_app;
GRANT INSERT (pharmacy_id, document_type, s3_object_key, s3_version_id)
    ON public.pharmacy_documents TO dawak_app;
GRANT INSERT (brand_name, generic_name, strength, dosage_form, manufacturer, country_of_origin,
              status, requested_by_pharmacy_id),
      UPDATE (brand_name, generic_name, strength, dosage_form, manufacturer, country_of_origin, status)
    ON public.medications TO dawak_app;
GRANT INSERT (pharmacy_id, medication_id, price, quantity_on_hand, last_verified_at, updated_at),
      UPDATE (price, quantity_on_hand, quantity_reserved, last_verified_at, updated_at)
    ON public.inventory_listings TO dawak_app;
GRANT INSERT (patient_id, inventory_listing_id, quantity, unit_price), UPDATE (status, updated_at)
    ON public.reservations TO dawak_app;

DO $sequences$
DECLARE table_name text;
DECLARE identity_sequence text;
BEGIN
    FOREACH table_name IN ARRAY ARRAY[
        'users', 'pharmacies', 'pharmacy_documents', 'medications', 'inventory_listings', 'reservations'
    ]
    LOOP
        identity_sequence := pg_get_serial_sequence('public.' || table_name, 'id');
        IF identity_sequence IS NULL THEN
            RAISE EXCEPTION 'Expected identity sequence for %', table_name;
        END IF;
        EXECUTE format('REVOKE ALL ON SEQUENCE %s FROM PUBLIC, dawak_app', identity_sequence);
        EXECUTE format('GRANT USAGE ON SEQUENCE %s TO dawak_app', identity_sequence);
    END LOOP;
END
$sequences$;

ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS dawak_runtime_read ON public.users;
DROP POLICY IF EXISTS dawak_runtime_register ON public.users;
CREATE POLICY dawak_runtime_read ON public.users FOR SELECT TO dawak_app USING (true);
CREATE POLICY dawak_runtime_register ON public.users FOR INSERT TO dawak_app
    WITH CHECK (role IN ('patient', 'pharmacy'));
COMMIT;
