-- Development only. Apply once to a freshly initialized development database.
BEGIN;
SET LOCAL search_path TO public;

INSERT INTO users (full_name, email, password_hash, phone, role) VALUES
    ('Nadia Fikri', 'admin@dawak.example', 'pbkdf2:sha256:1000000$78ad4c27028f6832$c6f7f15aa08c5f6b8795b885a0398026b733936b0f8e4bb403ea9273af6d8d1c', 'DEMO-0001', 'admin'),
    ('Youssef Nabil', 'youssef@dawak.example', 'pbkdf2:sha256:1000000$d07cb1ae01514059$de9cea2a42c7f15f95fa0bb78fabea03ee05c7ab6f8c5dc02dcb8e2bdf973936', 'DEMO-0002', 'patient'),
    ('Lina Samir', 'lina@dawak.example', 'pbkdf2:sha256:1000000$7dc8f179c73c5593$54ddd7962c6edc8a60858515de43b649dbf1e06578de91ccac1b219a7fedaf65', 'DEMO-0003', 'patient'),
    ('Omar Adel', 'omar@dawak.example', 'pbkdf2:sha256:1000000$e5155178687e60cf$efc0fd49b494e0544b594af7f9b53c522fe55522110ac2927458541ab0d766ac', 'DEMO-0004', 'patient'),
    ('Mariam Hafez', 'riverside@dawak.example', 'pbkdf2:sha256:1000000$c714583d86446fe0$783b68dc94143bfcc46f394274af4f90d59e03486766f687c50500839f3d7778', 'DEMO-0005', 'pharmacy'),
    ('Karim Amin', 'cedar@dawak.example', 'pbkdf2:sha256:1000000$397177a420129ea6$147d02548fa1e192489ead6000f86a60eb67a60eb3c18043616441f3b8cde958', 'DEMO-0006', 'pharmacy'),
    ('Dina Hassan', 'lotus@dawak.example', 'pbkdf2:sha256:1000000$742841787b8d75f5$82be6d90c63c2ed27ad403bbc9fc4f73996db002bd549079247e9ff330aa65a4', 'DEMO-0007', 'pharmacy');

INSERT INTO pharmacies (user_id, name, address, area, phone, status)
SELECT u.id, d.name, d.address, d.area, u.phone, d.status
FROM (VALUES
    ('riverside', 'Riverside Pharmacy', 'Demo Site 1, River Lane', 'Maadi, Cairo', 'approved'),
    ('cedar', 'Cedar Pharmacy', 'Demo Site 2, Cedar Lane', 'Dokki, Giza', 'pending'),
    ('lotus', 'Lotus Pharmacy', 'Demo Site 3, Lotus Lane', 'Nasr City, Cairo', 'suspended')
) AS d (account, name, address, area, status)
JOIN users u ON u.email = d.account || '@dawak.example';

-- Pharmacy document records are omitted because they require real S3 references.
INSERT INTO medications (brand_name, generic_name, strength, dosage_form, manufacturer,
                         country_of_origin, status, requested_by_pharmacy_id)
SELECT d.brand, d.generic, d.strength, d.form, d.manufacturer, d.origin, d.status, p.id
FROM (VALUES
    ('Feverelle', 'Paracetamol', '500 mg', 'Tablet', 'North Glen Labs', 'Ireland', 'approved', NULL),
    ('Allerwyn', 'Cetirizine', '10 mg', 'Tablet', 'Vale Trial Pharma', 'Germany', 'approved', NULL),
    ('Gastrelle', 'Omeprazole', '20 mg', 'Capsule', 'Vale Trial Pharma', 'Germany', 'approved', NULL),
    ('Cardivale', 'Amlodipine', '5 mg', 'Tablet', 'North Glen Labs', 'Ireland', 'approved', NULL),
    ('Glucowyn', 'Metformin', '500 mg', 'Tablet', 'Lumen Demo Labs', 'France', 'approved', NULL),
    ('Salburelle', 'Salbutamol', '100 mcg/dose', 'Inhaler', 'Lumen Demo Labs', 'France', 'approved', NULL),
    ('Lipivale', 'Atorvastatin', '20 mg', 'Tablet', 'Vale Trial Pharma', 'Germany', 'pending', 'Riverside Pharmacy'),
    ('Ferrowyn', 'Ferrous sulfate', '200 mg', 'Tablet', 'North Glen Labs', 'Ireland', 'rejected', 'Cedar Pharmacy')
) AS d (brand, generic, strength, form, manufacturer, origin, status, requester)
LEFT JOIN pharmacies p ON p.name = d.requester;

INSERT INTO inventory_listings (pharmacy_id, medication_id, price, quantity_on_hand,
                                quantity_reserved, last_verified_at)
SELECT p.id, m.id, d.price, d.on_hand, d.reserved, CURRENT_TIMESTAMP - d.age
FROM (VALUES
    ('Riverside Pharmacy', 'Feverelle', 65.00, 20, 2, INTERVAL '2 hours'),
    ('Riverside Pharmacy', 'Allerwyn', 95.00, 0, 0, INTERVAL '5 hours'),
    ('Riverside Pharmacy', 'Gastrelle', 125.00, 6, 0, INTERVAL '72 hours'),
    ('Riverside Pharmacy', 'Cardivale', 111.00, 10, 0, INTERVAL '4 hours'),
    ('Riverside Pharmacy', 'Lipivale', 145.00, 4, 0, INTERVAL '4 hours'),
    ('Cedar Pharmacy', 'Feverelle', 67.50, 12, 0, INTERVAL '3 hours'),
    ('Lotus Pharmacy', 'Glucowyn', 120.00, 5, 0, INTERVAL '3 hours')
) AS d (pharmacy, brand, price, on_hand, reserved, age)
JOIN pharmacies p ON p.name = d.pharmacy
JOIN medications m ON m.brand_name = d.brand;

INSERT INTO reservations (patient_id, inventory_listing_id, quantity, unit_price, status)
SELECT u.id, i.id, d.quantity, d.unit_price, d.status
FROM (VALUES
    ('youssef', 'Feverelle', 2, 65.00, 'confirmed'),
    ('lina', 'Feverelle', 1, 65.00, 'pending'),
    ('omar', 'Allerwyn', 1, 95.00, 'rejected'),
    ('lina', 'Cardivale', 2, 105.00, 'completed')
) AS d (account, brand, quantity, unit_price, status)
JOIN users u ON u.email = d.account || '@dawak.example'
JOIN medications m ON m.brand_name = d.brand
JOIN pharmacies p ON p.name = 'Riverside Pharmacy'
JOIN inventory_listings i ON i.medication_id = m.id AND i.pharmacy_id = p.id;

COMMIT;
