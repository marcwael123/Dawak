-- Run with psql -X as the database owner before deploying canonical area filters.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path TO pg_catalog, public;

WITH areas (local_name, canonical) AS (
    VALUES ('dokki', 'Dokki, Giza'),
           ('maadi', 'Maadi, Cairo'),
           ('nasr city', 'Nasr City, Cairo')
)
UPDATE public.pharmacies AS pharmacy
SET area = areas.canonical
FROM areas
WHERE lower(regexp_replace(btrim(pharmacy.area), '[[:space:]]*,[[:space:]]*', ', ', 'g'))
      IN (areas.local_name, lower(areas.canonical))
  AND pharmacy.area IS DISTINCT FROM areas.canonical;

COMMIT;
