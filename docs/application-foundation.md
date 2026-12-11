# Dawak shared application foundation

## Structure and ownership

`app/app.py` provides `create_app(test_config=None)` and registers the five Blueprints. `app/config.py` reads environment settings. `app/shared/` contains database and security helpers. Feature routes live in `app/<module>/routes.py`, with templates in `app/templates/<module>/`. Shared layout, components, and styles live in `app/templates/base.html`, `app/templates/components/`, and `app/static/css/style.css`. There is currently no JavaScript or image directory because the shared pages need neither.

| Owner | Blueprint | Method and path | Endpoint and access |
|---|---|---|---|
| Nadim Sherif | `search` | GET `/`, GET `/search` | `search.home`, `search.index`. Public. |
| John George | `auth` | GET `/login` | `auth.login`. Public. |
| Philopater Helmy | `pharmacy` | GET `/pharmacy` | `pharmacy.dashboard`. Pharmacy role. |
| Abdelrahman Ahmed | `admin` | GET `/admin` | `admin.dashboard`. Admin role. |
| Marc Wael | `reservations` | GET `/reservations` | `reservations.index`. Patient role. |
| Shared | Application | GET `/health` | `health`. Public, returns `{"status":"healthy","service":"dawak"}`. |
| Shared | Flask static files | GET `/static/<path:filename>` | `static`. Public. |

Add a route to your existing Blueprint and use `url_for("module.name")` for links. Keep route changes and templates in your own module. Add your tests in `tests/test_<module>.py`, using the shared test fixture where needed. Keep new endpoint names stable once another module links to them. Coordinate changes to `shared/`, `config.py`, the base template, or the schema with the team.

## Database interface

| Function | Behavior |
|---|---|
| `shared.db.get_db()` | Returns the psycopg connection for the current Flask application context. Rows are dictionaries. The connection opens lazily and closes at teardown. |
| `shared.db.transaction()` | Context manager that yields the connection. It commits on normal exit and rolls back on an exception. |

The connection uses autocommit for individual statements. Put related writes in a single `with transaction()` block, especially reservation and inventory changes. Use psycopg `%s` placeholders and a separate tuple for values.

```python
from shared.db import get_db

listing = get_db().execute(
    "SELECT id, price FROM inventory_listings WHERE id = %s",
    (listing_id,),
).fetchone()
```

Set `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` for database routes. `DB_HOST` and `DB_PORT` default to `db` and `5432`. `INVENTORY_FRESHNESS_HOURS` defaults to `48`. Follow the [database design and transaction rules](database-design.md) for the six-table schema.

## Security interface

| Function | Behavior |
|---|---|
| `shared.security.get_current_user()` | Returns a dictionary with `id`, `full_name`, `email`, and `role`, or `None`. Reads the database at most once per request and clears a session whose user no longer exists. |
| `shared.security.sign_in(user_id)` | Clears the previous session and stores an integer user ID. Call only after the auth workflow verifies credentials. |
| `shared.security.sign_out()` | Clears the session. Call from a CSRF-protected write route. |
| `shared.security.login_required(view)` | Use as `@login_required`. Returns HTTP 401 when the user is anonymous. |
| `shared.security.role_required(*roles)` | Use as `@role_required("pharmacy")`, for example. Returns HTTP 401 when anonymous and 403 when the database role is outside the allowed set. |
| `shared.security.csrf_token()` | Returns or creates the current session’s CSRF token. Also available as a Jinja global. |
| `shared.security.hash_password(password)` | Returns a Werkzeug-compatible password hash. |
| `shared.security.verify_password(password_hash, password)` | Verifies a password against a Werkzeug-compatible hash, including the development seed hashes. |

Use `session["user_id"]` for identity and resolve roles from the database. Flask signs the cookie, and the cookie contents are readable by the client, so keep sensitive data out of the session. `_csrf_token` is reserved for the shared CSRF helper. Authentication and role checks are separate from record ownership. Pharmacy and reservation routes must still scope database queries to the authorized pharmacy or patient.

Generate a unique value with `python -c "import secrets; print(secrets.token_hex(32))"` and set `SECRET_KEY` in the environment or the existing service environment file. Startup requires at least 32 characters and rejects the example placeholder. Keep the key private and stable across app instances. Session cookies use Secure, HttpOnly, and SameSite=Lax. Serve deployed session traffic over HTTPS.

The application requires CSRF validation for methods other than GET, HEAD, and OPTIONS. Include `csrf_field()` in each write form. Programmatic writes can send the same token in the `X-CSRF-Token` header. Keep GET handlers read-only.

## Add a page

Create a template under your module and render it from a route on that module’s `bp`. Apply the shared decorators below the route decorator when the page requires a role. This template assumes the owning module has added a POST endpoint called `pharmacy.update_listing`.

```jinja
{% extends 'base.html' %}
{% from 'components/ui.html' import csrf_field, field, submit_button %}
{% block title %}Edit listing{% endblock %}
{% block content %}
  <h1>Edit listing</h1>
  <form method="post" action="{{ url_for('pharmacy.update_listing', listing_id=listing.id) }}">
    {{ csrf_field() }}
    {{ field('price', 'Price', value=listing.price) }}
    {{ submit_button('Save') }}
  </form>
{% endblock %}
```

The base includes navigation, footer, and flash messages. The UI macros provide `link_button`, `search_field`, `card`, `status`, and `empty_state` alongside the form helpers above. Use semantic table markup inside `.table-scroll` and pass validation messages through `field(..., error=message)`. Flash with category `error` for an error announcement.

## Local development and tests

Use Python 3.12 to match the image. From the repository root, install the existing requirements in a virtual environment. To run the server locally, set a generated `SECRET_KEY` and run `python -m flask --app app run` from the `app/` directory. Public placeholders and `/health` work before a database is configured. For routes that need a database, set the PostgreSQL variables for an isolated development database. The [database guide](../database/README.md) covers initialization and optional seeding.

To run source tests from the repository root:

```sh
python -m pip install -r app/requirements.txt
PYTHONPATH=app python -m unittest discover -s tests -p test_application.py -v
```

In PowerShell, use `$env:PYTHONPATH = (Resolve-Path app).Path` followed by `python -m unittest discover -s tests -p test_application.py -v`.

For module tests, subclass `ApplicationTestCase` in `tests/test_application.py`. Its `set_user(user_id)` fixture writes a session through the Flask test client in process. Pair it with a mocked user lookup or a synthetic user in a separate test database. Only these test clients have the fixture. This lets feature owners test authorization while John builds the login workflow.

Set `DAWAK_TEST_DATABASE=1` and supply the PostgreSQL settings to opt into the two application database tests on an isolated database loaded with the development seed. Run `tests/test_database.py` against the same seeded test database to verify the original schema tests. Don’t point these tests at shared or production data.

## Docker integration pending a shared team hands-on session

The existing image copies only `app.py`. It cannot run the new foundation because it lacks the imported modules, templates, and stylesheet. Container tests used the existing image with the new source mounted read-only. Packaging and smoke testing a rebuilt image through Nginx remain pending the shared team hands-on session.

During that session, Marc will replace the single-file copy instruction in the final runtime stage of `app/Dockerfile`:

```dockerfile
COPY --chown=appuser:appuser app.py .
```

with:

```dockerfile
COPY --chown=appuser:appuser . .
```

The existing build context is `./app`; its `.dockerignore` excludes local environment files. This copy includes configuration, Blueprints, templates, and CSS. Set a real `SECRET_KEY` in the service environment before building and starting `web`. Run `docker compose up -d --build --wait` and check `/`, `/health`, and `/static/css/style.css` through the existing frontend service. The database schema and storage configuration remain the same.

**Deployment consideration still open.** Deployed session traffic requires HTTPS because session cookies use the Secure flag. TLS configuration and end-to-end session verification remain pending deployment work.

## Team handoff

- [ ] Marc and the team apply the manual Dockerfile change and run the image-level smoke tests together.
- [ ] John wires verified credentials to `sign_in(user_id)` and uses an authenticated, CSRF-protected sign-out route.
- [ ] Nadim filters public search by approval and the shared freshness threshold.
- [ ] Philopater scopes pharmacy routes to the user’s pharmacy, and Abdelrahman protects review routes with the admin role.
- [ ] Marc scopes patient routes to the signed-in patient and follows the documented stock and reservation transaction rules.
- [ ] Each member adds tests for their module using a test client and synthetic fixtures, and coordinates changes only when a shared interface needs to evolve.
