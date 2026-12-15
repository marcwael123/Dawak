# Dawak | Authentication and local Docker verification

John George · CSE363 Cloud Computing · feature/john · 15 December 2026

## Result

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

The review run passed 22 tests with no failures. Eleven tests requiring isolated PostgreSQL were skipped. The login tests use SQLite and the registration unit tests mock database calls. Run the database suite against a dedicated disposable seeded database before relying on those checks.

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
