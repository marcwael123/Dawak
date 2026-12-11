BEGIN;
SET LOCAL search_path TO public;

CREATE TABLE users (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(255) NOT NULL,
    password_hash TEXT NOT NULL,
    phone VARCHAR(20) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('patient', 'pharmacy', 'admin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX users_email_lower_uidx ON users (lower(email));

CREATE TABLE pharmacies (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id BIGINT NOT NULL UNIQUE REFERENCES users (id) ON DELETE RESTRICT,
    name VARCHAR(150) NOT NULL,
    address TEXT NOT NULL,
    area VARCHAR(100) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'approved', 'rejected', 'suspended')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE pharmacy_documents (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pharmacy_id BIGINT NOT NULL REFERENCES pharmacies (id) ON DELETE RESTRICT,
    document_type VARCHAR(50) NOT NULL,
    s3_object_key TEXT NOT NULL,
    s3_version_id TEXT NOT NULL,
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX pharmacy_documents_pharmacy_idx ON pharmacy_documents (pharmacy_id);

CREATE TABLE medications (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    brand_name VARCHAR(150) NOT NULL,
    generic_name VARCHAR(150) NOT NULL,
    strength VARCHAR(50) NOT NULL,
    dosage_form VARCHAR(50) NOT NULL,
    manufacturer VARCHAR(150) NOT NULL,
    country_of_origin VARCHAR(100) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'approved', 'rejected', 'suspended')),
    requested_by_pharmacy_id BIGINT REFERENCES pharmacies (id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX medications_approved_brand_idx ON medications (lower(brand_name) text_pattern_ops)
    WHERE status = 'approved';
CREATE INDEX medications_approved_generic_idx ON medications (lower(generic_name) text_pattern_ops)
    WHERE status = 'approved';
CREATE INDEX medications_requester_idx ON medications (requested_by_pharmacy_id);

CREATE TABLE inventory_listings (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pharmacy_id BIGINT NOT NULL REFERENCES pharmacies (id) ON DELETE RESTRICT,
    medication_id BIGINT NOT NULL REFERENCES medications (id) ON DELETE RESTRICT,
    price NUMERIC(10,2) NOT NULL CHECK (price >= 0 AND price <> 'NaN'::NUMERIC),
    quantity_on_hand INTEGER NOT NULL CHECK (quantity_on_hand >= 0),
    quantity_reserved INTEGER NOT NULL DEFAULT 0 CHECK (quantity_reserved >= 0),
    last_verified_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (pharmacy_id, medication_id),
    CHECK (quantity_reserved <= quantity_on_hand)
);

CREATE INDEX inventory_listings_medication_idx ON inventory_listings (medication_id);

CREATE TABLE reservations (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    patient_id BIGINT NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    inventory_listing_id BIGINT NOT NULL REFERENCES inventory_listings (id) ON DELETE RESTRICT,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(10,2) NOT NULL CHECK (unit_price >= 0 AND unit_price <> 'NaN'::NUMERIC),
    status VARCHAR(20) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'confirmed', 'rejected', 'completed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX reservations_patient_created_idx ON reservations (patient_id, created_at DESC);
CREATE INDEX reservations_listing_status_idx ON reservations (inventory_listing_id, status);

COMMIT;
