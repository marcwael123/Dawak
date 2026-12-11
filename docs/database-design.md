# Dawak database design

## Entity relationships

```mermaid
erDiagram
    users ||..o| pharmacies : owns
    pharmacies ||..o{ pharmacy_documents : submits
    pharmacies o|..o{ medications : requests
    pharmacies ||..o{ inventory_listings : lists
    medications ||..o{ inventory_listings : appears_in
    users ||..o{ reservations : places
    inventory_listings ||..o{ reservations : receives

    users {
        bigint id PK
        varchar(150) full_name
        varchar(255) email UK "unique on lower(email)"
        text password_hash
        varchar(20) phone
        varchar(20) role
        timestamptz created_at
    }
    pharmacies {
        bigint id PK
        bigint user_id FK,UK
        varchar(150) name
        text address
        varchar(100) area
        varchar(20) phone
        varchar(20) status
        timestamptz created_at
    }
    pharmacy_documents {
        bigint id PK
        bigint pharmacy_id FK
        varchar(50) document_type
        text s3_object_key
        text s3_version_id
        timestamptz uploaded_at
    }
    medications {
        bigint id PK
        varchar(150) brand_name
        varchar(150) generic_name
        varchar(50) strength
        varchar(50) dosage_form
        varchar(150) manufacturer
        varchar(100) country_of_origin
        varchar(20) status
        bigint requested_by_pharmacy_id FK "nullable"
        timestamptz created_at
    }
    inventory_listings {
        bigint id PK
        bigint pharmacy_id FK
        bigint medication_id FK
        numeric price "precision 10 scale 2"
        integer quantity_on_hand
        integer quantity_reserved
        timestamptz last_verified_at
        timestamptz updated_at
    }
    reservations {
        bigint id PK
        bigint patient_id FK
        bigint inventory_listing_id FK
        integer quantity
        numeric unit_price "precision 10 scale 2"
        varchar(20) status
        timestamptz created_at
        timestamptz updated_at
    }
```

A pharmacy belongs to one user, and a user can own at most one pharmacy. A pharmacy can have many documents, request many medications, and list many medications through inventory. A medication can have zero or one requesting pharmacy and appear in many listings. A reservation belongs to one user and one listing. Each user or listing can have many reservations. The listing's pharmacy and medication together form a unique key.

## PostgreSQL rules

- Every table has a generated BIGINT identity primary key. All columns are required except the requesting pharmacy. Foreign keys restrict deletion while dependent rows exist, preserving links to historical reservations.
- The unique index on `lower(email)` rejects case-only duplicates and supports lookups using the same expression. The schema also enforces one pharmacy per user and one listing per pharmacy-medication pair.
- Checks enforce the permitted roles and statuses, finite nonnegative prices, nonnegative on-hand and reserved counts, reserved counts at most equal to on-hand counts, and positive reservation quantities.
- Timestamps default to the transaction time on insert. Pharmacy, medication and reservation status default to `pending`, and reserved stock defaults to zero. Flask must update modification and verification timestamps when appropriate.
- Partial indexes support case-insensitive brand and generic name prefix searches over approved medications using `lower(name) LIKE 'prefix%'` with the appropriate column and `status = 'approved'`. The listing's unique key supports pharmacy inventory queries. A medication index supports reverse inventory lookup. Reservation indexes support patient history by creation time and lookup by listing and status.
- Documents store an S3 key and version ID. Reservations store their own unit price. Available quantity is computed as `quantity_on_hand - quantity_reserved`.

## Flask rules

- Public search requires no login. Filter for approved pharmacies and medications, and use `last_verified_at >= CURRENT_TIMESTAMP - INTERVAL '48 hours'` for fresh stock. Calculate available quantity from the listing at query time.
- Only authenticated patients can create reservations. Only a pharmacy user can manage the pharmacy linked to their account. Check the role when associating a user with a pharmacy or reservation, and verify ownership on each authorized inventory or reservation operation.
- An administrator can add a medication directly with no requester and explicitly set the approval status. A pharmacy request starts pending and records the requesting pharmacy. Restrict approval and rejection of medication requests to administrators.
- Validate account and contact details, hash passwords, and authorize S3 document access. Store real version IDs when uploads are implemented.
- At reservation creation, select the current listing price in the same database operation that stores the pending reservation, for example with an `INSERT ... SELECT`. Preserve that snapshot on later transitions. Create pending and reject pending reservations without adjusting stock.
- Confirm inside a single transaction. Lock the reservation row and verify ownership, status and eligibility. Use a conditional inventory update that increments reserved stock only where `quantity_on_hand - quantity_reserved >= requested_quantity`. PostgreSQL serializes competing updates to the same listing and rechecks the condition. Verify one row changed before updating the reservation from pending to confirmed. Roll back both changes on failure and handle retries by checking the reservation's current state.
- Complete only a confirmed reservation. In one transaction, lock the reservation and subtract its quantity from both on-hand and reserved inventory before marking it completed. If a workflow later allows rejecting a confirmed reservation, release the reserved amount in the same transaction as the rejection. Use the same lock order for both operations and roll back on any failed update.
- Update `updated_at` on writes. Refresh `last_verified_at` when the pharmacy actually verifies inventory. Let database checks reject any inventory edit that lowers on-hand below the reserved quantity, and surface the conflict to the pharmacy.
