\set ON_ERROR_STOP on
WITH demo_users AS (
    SELECT id, role, password_hash FROM public.users
    WHERE email LIKE '%@dawak-egypt-demo.invalid'
), demo_branches AS (
    SELECT p.id, p.area FROM public.pharmacies p JOIN demo_users u ON u.id = p.user_id WHERE u.role = 'pharmacy'
), demo_stock AS (
    SELECT i.* FROM public.inventory_listings i JOIN demo_branches p ON p.id = i.pharmacy_id
), demo_reservations AS (
    SELECT r.* FROM public.reservations r JOIN demo_users u ON u.id = r.patient_id
    JOIN demo_stock i ON i.id = r.inventory_listing_id WHERE u.role = 'patient'
)
SELECT (SELECT count(*) FROM demo_users WHERE role = 'patient') AS patients,
       (SELECT count(*) FROM demo_users WHERE role = 'pharmacy') AS pharmacy_accounts,
       (SELECT count(*) FROM demo_users WHERE password_hash = '!') AS locked_accounts,
       (SELECT count(*) FROM demo_branches) AS branches,
       (SELECT count(DISTINCT area) FROM demo_branches) AS areas,
       (SELECT count(DISTINCT medication_id) FROM demo_stock) AS medication_presentations,
       (SELECT count(*) FROM demo_stock) AS listings,
       (SELECT count(*) FROM demo_reservations) AS reservations,
       (SELECT count(*) FROM public.pharmacy_documents d JOIN demo_branches p ON p.id = d.pharmacy_id) AS document_refs,
       (SELECT count(*) FROM demo_stock i
           WHERE i.quantity_reserved <> (
               SELECT coalesce(sum(r.quantity), 0) FROM public.reservations r
               WHERE r.inventory_listing_id = i.id AND r.status = 'confirmed'
           )) AS held_stock_mismatches;
