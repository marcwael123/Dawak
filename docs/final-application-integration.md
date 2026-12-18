# Dawak final application integration

The integration keeps the existing Flask Blueprints and PostgreSQL schema. Public requests enter through Nginx. Flask handles authentication, search, pharmacy inventory, administration, and reservations. PostgreSQL stores application data and exact verification-document references. Private, versioned S3 holds documents. At this integration milestone EC2, VPC, EBS, and IAM setup remained cloud-phase work. Later records are listed in the [submission evidence register](submission/evidence-index.md).

## Contribution record

| Member | Original work | Integration changes |
|---|---|---|
| John George | Authentication, registration, approval-aware sessions, document intake and storage contract | Integrated the concrete storage provider and a fail-closed registration default. Updated regression coverage for version and cleanup behavior. |
| Nadim Sherif | Public medication search, area filtering, and reservation links | Bound the shared freshness setting and validated malformed input. Added PostgreSQL coverage for configuration consistency. |
| Philopater Helmy | Pharmacy dashboard, inventory management, and row-locking stock checks | Added approval checks in write transactions and pending medication requests. Updated authorization and concurrency tests. |
| Marc Wael | Application foundation, reservations, Docker integration, and team integration | Coordinated the integration and updated the reservation regression to reflect session revocation. |
| Abdelrahman's assigned scope | Admin dashboard and S3 application integration | Marc and Codex completed the unfinished application work during this integration. Abdelrahman was assigned the live S3 workstream. Marc confirmed S3 implementation and verification were shared team contributions. The available cloud artifacts support the team result without assigning individual command execution. |

Codex assisted with implementation, tests, documentation, and integration. Existing contributor commits retain their original authors. The integration does not attribute the newly implemented Admin or storage code to Abdelrahman.

## Configuration and local development

Use the existing database setup and `.env.example` for names, with private local values. Generate a random `SECRET_KEY` and supply database connection settings. `INVENTORY_FRESHNESS_HOURS` defaults to 48 and controls Search, Pharmacy, and Reservations. Run `python -m flask --app app run` from `app/` for source development, or use the existing Compose configuration for containers. Use HTTPS for deployed session traffic.

Set `AWS_REGION` and `S3_BUCKET_NAME` to the approved private, versioned verification bucket. Enable S3 Block Public Access, restrict the verification prefix, and give EC2 the approved instance role through the normal boto3 credential chain. The adapter checks that bucket versioning is enabled before upload, uses server-side encryption, requests no public ACL, and retains the exact version returned by S3. The role needs `s3:GetBucketVersioning` and the narrowly scoped object operations for uploading, verifying and downloading specific versions, and compensating failed registrations. Confirm the actual role grants with John. Keep temporary credentials, bucket data, and signed URLs out of Git and shared logs.

Pharmacy registration returns HTTP 503 when storage is unavailable. Source-only work on other modules can use the existing local synthetic seed. Tests inject a fake provider. The legacy no-document path is available only when explicitly enabled in a Flask test configuration.

Admins review verification metadata and download a PDF with a 60-second exact-version URL issued only after server-side role and application checks. Approval records the administrator's explicit selection and checks that the selected PDF version is readable. Suspension revokes pharmacy operation access without deleting reservation history. Confirmed reservations at a suspended pharmacy remain recorded and require an agreed team process before they can be fulfilled.

## Storage failures and recovery

A known failed database write attempts exact-version cleanup. An uncertain commit retains the version because the write may have committed. For a logged uncertain upload or commit, identify the exact candidate version through the authorized storage operator. With the application connected to the correct deployment database, run `flask --app app reconcile-document KEY VERSION` from `app/` first. It takes the same PostgreSQL advisory lock as registration and refuses referenced versions. Re-run with `--delete` only after confirming the candidate and dry-run result. A lost upload response may require the storage operator to enumerate versions of the logged key. This is an operator workflow, with no background worker or automatic cross-system transaction.

## Invariants

Pharmacy inventory writes lock the listing and check the approved pharmacy and reserved balance in the same transaction. Reservation transitions check approval under a lock as well. A confirmation and a competing stock reduction can succeed only in an order that preserves the reserved balance. Public Search always uses approved medications, approved pharmacies, fresh listings, and positive available stock.

Pharmacy medication requests start pending and identify the requester. Admin approval updates the original row. Catalog writes serialize duplicate checks using a transaction advisory lock. Duplicate identity compares the six submitted medication fields after trimming and case normalization. Administrative status and details changes keep existing inventory and reservation references.

## Verification procedure

Use a dedicated PostgreSQL data directory with the existing Compose file. Wait for the final TCP listener and query the schema before seeding. During initial startup, the existing socket-based health check may briefly report healthy before the entrypoint commits the schema. Use `DAWAK_TEST_DATABASE=1` with a synthetic seeded database and run `python -m unittest discover -s tests -v` with `app/` on `PYTHONPATH`. The rebuilt-image run mounts the tests read-only and uses the application source baked into the image. S3 tests use mocks and synthetic PDFs.

## Observed integration results

The combined Docker build and Flask route registration passed. A running Flask process served `/health` and seeded Search successfully. The full suite ran **70 tests with 70 passed, 0 failed, and 0 skipped**. PostgreSQL 16 ran in a fresh isolated Compose project. The suite included mock SDK responses and a fake private storage provider, which do not verify AWS access.

| Workflow | Observed result |
|---|---|
| A · Pharmacy registration and approval | A synthetic PDF was submitted, its exact mock version was saved, pending login was denied, and authorized Admin review enabled pharmacy access. Anonymous and non-admin downloads were denied. |
| B · Medication request and approval | The request stayed pending and unavailable for inventory until Admin approved the existing record. Duplicate requests were rejected. The approved medication then became selectable and was added. |
| C · Search and reservations | Stock counted 10 physical, 0 reserved, 10 available while pending. Confirmation produced 10/3/7. A reduction below reserved stock and direct reserved-field input left the invariant intact. Collection produced 7/0/7 and the status and stored price remained correct. |
| D · Security and concurrency | Cross-pharmacy edits, suspended sessions, invalid CSRF, unauthorized documents, stale or unapproved results, and malformed search input behaved as expected. Concurrent confirmations and a concurrent stock edit versus confirmation preserved inventory invariants. |

## Cloud handoff

- Nadim verifies the VPC, subnet routes, network isolation, and regional cost and cleanup evidence.
- Marc verifies EC2 and Docker deployment, reusable CLI operations, and system integration.
- John verifies effective IAM permissions and allowed and denied actions.
- Philopater verifies EBS mounts, persistence, snapshots, and recovery.
- Abdelrahman provisions and verifies the private versioned S3 bucket and authorized document workflow with John.

Azure needs a separately approved architecture, credentials, cost review, and repeatable deployment verification. An Agent/MCP extension needs an agreed use case, scoped access, and a test environment with synthetic data. Both remain outside this integration.
