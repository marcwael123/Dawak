-- Owner-operated; dry run unless -v apply_demo_refresh=on is supplied.
\set ON_ERROR_STOP on
\if :{?demo_listing_ids}
\else
  DO $$ BEGIN RAISE EXCEPTION 'Supply reviewed synthetic listing IDs via -v demo_listing_ids=ID,ID'; END $$;
\endif
\if :{?apply_demo_refresh}
\else
  \set apply_demo_refresh off
\endif

BEGIN;
SET LOCAL search_path TO pg_catalog, public;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';
SELECT pg_advisory_xact_lock(363, 20261218);

CREATE TEMP TABLE selected_ids (id bigint PRIMARY KEY CHECK (id > 0)) ON COMMIT DROP;
INSERT INTO selected_ids SELECT unnest(string_to_array(:'demo_listing_ids', ',')::bigint[]);

WITH refreshed AS (
    UPDATE public.inventory_listings i
       SET last_verified_at = CURRENT_TIMESTAMP
      FROM public.pharmacies p, public.users u, public.medications m, selected_ids s
     WHERE i.id = s.id
       AND i.pharmacy_id = p.id AND p.user_id = u.id AND i.medication_id = m.id
       AND p.status = 'approved' AND m.status = 'approved'
       AND u.role = 'pharmacy'
       AND u.full_name ~ '^Pharmacy Demo ([1-9]|1[0-9]|2[0-6])$'
       AND u.email = 'pharmacy-' || lpad(split_part(u.full_name, ' ', 3), 2, '0') || '@dawak-egypt-demo.invalid'
       AND u.phone = 'DEMO-ph-' || split_part(u.full_name, ' ', 3)
       AND p.phone = u.phone
       AND p.name LIKE '% - Fictional demo branch ' || lpad(split_part(u.full_name, ' ', 3), 2, '0')
       AND p.address = 'Fictional branch. No real street address or affiliation.'
    RETURNING i.id
)
SELECT count(*) > 0 AND count(*) = (SELECT count(*) FROM selected_ids) AS valid,
       coalesce(string_agg(id::text, ',' ORDER BY id), '') AS refreshed_ids
FROM refreshed \gset

\if :valid
  \echo Synthetic listing IDs selected: :refreshed_ids
\else
  DO $$ BEGIN RAISE EXCEPTION 'Every selected ID must belong to an approved Egyptian demo branch and medication'; END $$;
\endif
\if :apply_demo_refresh
  COMMIT;
\else
  ROLLBACK;
  \echo Dry run only. Review the IDs before applying.
\endif
