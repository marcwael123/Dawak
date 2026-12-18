\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL TIME ZONE 'UTC';
SELECT relation, id, checksum
FROM (
    SELECT 'users' AS relation, id, md5(to_jsonb(u)::text) AS checksum FROM public.users u
    UNION ALL SELECT 'pharmacies', id, md5(to_jsonb(p)::text) FROM public.pharmacies p
    UNION ALL SELECT 'medications', id, md5(to_jsonb(m)::text) FROM public.medications m
    UNION ALL SELECT 'inventory_listings', id, md5(to_jsonb(i)::text) FROM public.inventory_listings i
    UNION ALL SELECT 'reservations', id, md5(to_jsonb(r)::text) FROM public.reservations r
    UNION ALL SELECT 'pharmacy_documents', id, md5(to_jsonb(d)::text) FROM public.pharmacy_documents d
) AS manifest
ORDER BY relation, id;
COMMIT;
