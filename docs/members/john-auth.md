# Dawak | Authentication and local Docker verification

John George · CSE363 Cloud Computing · feature/john · Updated 16 December 2026

## Original Docker result

The patient and pharmacy test accounts signed in with their original passwords after Docker Compose removed and recreated the containers. PostgreSQL retained patient ID 1 and pharmacy user ID 3 with approved status. The local bind mount preserved the database independently of the containers.

## Implementation

- GET and POST /register/patient and /register/pharmacy share validation. The route selects the role. The server validates required fields, confirms passwords of 12–128 characters and stores a Werkzeug hash. PostgreSQL enforces case-insensitive email uniqueness.
- Pharmacy registration inserts the user and linked pharmacy in one transaction. New pharmacies start pending. A failed second insert rolls back the first.
- POST /login verifies the password and checks pharmacy approval before establishing a session. Patients go to /search, approved pharmacies to /pharmacy and administrators to /admin.
- Shared session lookup reloads the role and checks pharmacy approval. POST /logout requires authentication and CSRF protection and clears the session.
- The navigation links patients to /reservations and pharmacies to /reservations/manage. Marc's reservation handlers retain responsibility for scoping records to the signed-in account.

## Manual evidence from the local Docker stack

John tested the following workflows through Nginx, Flask and PostgreSQL.

| Check | Observed result |
|---|---|
| Patient registration and login | Account created. My reservations displayed the empty state. |
| Patient requests /admin and /pharmacy | Both returned 403. |
| Logout followed by /reservations | Redirect to login, then 401 on the protected page. |
| Incorrect password | Generic rejection. Reservations remained unauthorized. |
| Duplicate email | Registration rejected. |
| Pharmacy registration | Dawak Test Pharmacy linked to user 3. Pending login displayed the approval message. |
| Local approval simulation | A targeted SQL update changed one pending row to approved. The pharmacy approval interface was not tested. |
| Approved pharmacy | Dashboard and reservation management opened. Patient reservations and admin dashboard returned 403. |
| Container recreation | Three containers and the network were removed, then recreated. All services reported healthy. |
| Fresh authentication | Both accounts signed in again and opened their respective reservation pages. |

### Administrator access

John created local administrator ID 4 through the Flask shell using the shared password hashing helper after the persistence test. Public registration exposes only patient and pharmacy accounts.

| Administrator check | Observed result |
|---|---|
| Login and access to /admin | Dashboard opened. |
| /reservations, /pharmacy and /reservations/manage | All three requests returned 403 while signed in. |
| Fresh request to /admin after sign-out | Returned 401. The browser no longer had an authenticated admin session. |
| Public /search page | Loaded while signed out. This page does not require administrator access. |

The admin dashboard route already existed. John connected the common login, role redirect and navigation to it. The admin module owns verification decisions. The shared authentication code checks the resulting pharmacy status at sign-in and during session lookup.

### Persistence evidence

From the local project root, John ran these commands after creating the accounts. The first command interrupts local service.

~~~powershell
docker compose down
docker compose up -d --wait
"SELECT u.id, u.role, p.name, p.status FROM users u LEFT JOIN pharmacies p ON u.id = p.user_id ORDER BY u.id;" | docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At'
~~~

PostgreSQL returned the following rows.

~~~text
1|patient||
3|pharmacy|Dawak Test Pharmacy|approved
~~~

The local directory ./pgdata maps to /var/lib/postgresql/data. This test covers local persistence only. AWS EBS persistence, backup and restore require separate tests.

## Automated checks

Run from the repository root with the dependencies in app/requirements.txt installed. The following PowerShell commands select the local test suite.

~~~powershell
$env:PYTHONPATH="app;tests"
$env:DAWAK_TEST_DATABASE="0"
python -B -m unittest test_auth test_application test_login test_reservations -v
~~~

The original local run passed 22 tests and skipped 11 database cases. The follow-up run below includes the database cases.

## Review follow-up on 16 December

The baseline at 53e7e67 passed 39 of 40 tests. The first revision passed 44 of 45. After additional upload and commit-failure checks, 47 of 48 passed with zero skipped. All 23 tests in test_auth, test_auth_review and test_login passed. PostgreSQL-backed tests ran against a fresh loopback-only PostgreSQL 16.16 cluster with synthetic seed data. Unit tests still use mocks or SQLite where specified. Docker was unavailable for this rerun. Neither the local Compose database nor AWS was used.

To repeat, initialize an empty isolated PostgreSQL 16 database with database/schema.sql and database/seed.sql. Set DB_HOST, DB_PORT, POSTGRES_DB, POSTGRES_USER and POSTGRES_PASSWORD in a fresh shell for that disposable instance only. Use the app dependencies and a test secret. Never run discovery against a deployment database.

~~~powershell
$env:PYTHONPATH="app;tests"
$env:DAWAK_TEST_DATABASE="1"
python -B -m unittest discover -s tests -v
~~~

The remaining failure is test_freshness_and_approval_checked_at_creation_and_confirmation in tests/test_reservations.py at line 165. The test expects a service message. The existing session guard rejects the suspended pharmacy earlier with HTTP 401. The new independent test verifies the session loses user_id and every reservation and inventory row remains identical. Marc owns the original assertion. Keep the later pending-medication assertion for approved pharmacies. The review left the guard and Marc's tests unchanged on feature/john.

In a separate disposable copy, changing only the suspended-pharmacy assertion to HTTP 401 and checking the reservation and stock before and after the request gave 48 passes out of 48. That result is conditional on Marc accepting the proposed test update. The branch still has one failing test.

## Pharmacy documents and storage handoff

The proposed registration contract uses one verification PDF up to 5 MiB. Confirm document types, count, size, key prefix and cleanup ownership with Abdelrahman before merge. The upload field appears when S3_BUCKET_NAME is set or the storage extension is registered. With neither configured the original document-free flow remains available for local testing. Deployment must require storage configuration. When storage is configured but the provider lacks the upload or cleanup method, the pharmacy page displays an availability notice and returns 503 before starting a database transaction. The form rejects extra attachments and the patient endpoint rejects files.

The shared provider should register app.extensions["pharmacy_documents"] and implement put_private(key, data) returning the exact version ID plus delete_version(key, version). Use a private, versioned bucket and bounded timeouts. The generated key uses a random identifier. Registration checks file count, MIME type, extension, size and PDF markers. These are preliminary checks. A production provider needs content validation and a safe review process. The proxy request limit must accommodate multipart overhead. The application request cap is 5 MiB plus 128 KiB.

The registration transaction creates the user and pending pharmacy, uploads the document and inserts its key and version into pharmacy_documents. Duplicate email checks precede upload. Upload failure rolls back database changes. A rejected reference insert triggers deletion of that exact version. When the commit response is lost, the application retains the version for reconciliation to avoid deleting a potentially committed document. Mocked provider tests covered failures and version tracking with real PostgreSQL. No real storage adapter has been verified.

Cleanup limitations remain. A timeout after storage accepts a write, an invalid version response, a crash, an uncertain commit or a failed deletion can leave unreferenced objects. Logs identify keys for reconciliation. The storage owner must arrange durable reconciliation and verify database references before deleting anything. No automatic retry worker exists. Do not claim orphan-free operation or merge the upload path as production-ready yet.

See the [IAM matrix and lab plan](john-iam.md). AWS tests remain pending.

## References and contribution disclosure

- [Team database design](../database-design.md), [application foundation](../application-foundation.md) and [reservation ownership](marc-reservations.md).
- [Flask file uploads](https://flask.palletsprojects.com/en/stable/patterns/fileuploads/) and [Psycopg transaction management](https://www.psycopg.org/psycopg3/docs/basic/transactions.html).
- [S3 operation permissions](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-with-s3-policy-actions.html).

John performed the original Docker build, permission checks, manual browser authentication, local admin setup, SQL approval simulation and container recreation. OpenAI Codex assisted with application code, test design, the isolated PostgreSQL reruns, analysis and documentation. The planned S3 and IAM activities have no live evidence yet.

## Code walkthrough

| File | What to review |
|---|---|
| app/auth/routes.py | Follow login from credential lookup through verify_password, sign_in and the role redirect. Follow _register from validation through the transaction. |
| app/shared/security.py | get_current_user reloads the database role and excludes unapproved pharmacies. The existing role guard distinguishes missing authentication (401) from a disallowed role (403). |
| app/templates/auth/ | Login and the two registration pages use CSRF tokens. The registration pages share register.html. |
| app/templates/components/nav.html | Role-specific links and the sign-out form. Server-side guards enforce permissions even if users enter a URL directly. |
| tests/test_auth.py and tests/test_login.py | Registration, credential failures, role redirects, revoked pharmacy approval, token rotation and logout. |

See [Docker security evidence](john-docker-security.md) for container permissions and runtime configuration.

## Review notes

- Session cookies use Secure, HttpOnly and SameSite=Lax. Verify HTTPS and session behavior on the deployment hostname.
- Duplicate registration reveals whether an email already exists. Review that tradeoff and add login rate limits before public exposure.
- The web process runs as UID 1000. It can modify app.py because it owns the file. Consider keeping application source root-owned and granting write access only where needed.
- The reservation checks covered authorized access and empty lists. Creating, confirming and completing a reservation with inventory remains a separate team workflow.
- The admin account was created after container recreation. Its persistence was not tested separately. AWS deployment and IAM permission testing remain outstanding.

Final integration adds the concrete S3 adapter, authorized Admin review and a manual exact-version reconciliation command. The local registration fallback is restricted to test configuration. See the [integration report](../final-application-integration.md) for the current behavior, attribution, and test scope.
