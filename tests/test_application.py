"""Source-level tests and opt-in PostgreSQL checks for the shared Flask app."""

import os
import re
import secrets
import unittest
from unittest.mock import Mock, patch

from flask import flash, render_template_string, session

from app import create_app
from shared.db import get_db, transaction
from shared.security import hash_password, sign_in, sign_out, verify_password


class ApplicationTestCase(unittest.TestCase):
    """Create an isolated Flask application with an ephemeral signing key."""

    def setUp(self):
        self.app = create_app({"TESTING": True, "SECRET_KEY": secrets.token_hex(32),
                               "ALLOW_TEST_REGISTRATION_WITHOUT_DOCUMENT": True})
        self.client = self.app.test_client()

    def set_user(self, user_id):
        """Set the signed session in the test client only."""
        with self.client.session_transaction() as state:
            state["user_id"] = user_id


class ApplicationTests(ApplicationTestCase):
    def test_app_requires_secret_key(self):
        for key in (None, "replace_with_random_secret", "too-short"):
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError, "SECRET_KEY"):
                create_app({"SECRET_KEY": key})

    def test_demo_disabled_password_cannot_authenticate(self):
        self.assertFalse(verify_password("!", "!"))
        self.assertFalse(verify_password("!", secrets.token_urlsafe(32)))

    def test_blueprints_register_expected_routes(self):
        self.assertEqual(set(self.app.blueprints), {"search", "auth", "pharmacy", "admin", "reservations"})
        expected = {
            "/": "search.home",
            "/search": "search.index",
            "/login": "auth.login",
            "/pharmacy": "pharmacy.dashboard",
            "/admin": "admin.dashboard",
            "/reservations": "reservations.index",
            "/health": "health",
        }
        routes = {rule.rule: rule.endpoint for rule in self.app.url_map.iter_rules()}
        self.assertEqual({path: routes[path] for path in expected}, expected)

    def test_public_pages_use_shared_layout(self):
        for path, heading in (("/", "Find your medication closer to home."), ("/search", "Medication search"),
                              ("/login", "Sign in")):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertRegex(response.text, rf"<h1(?:\s[^>]*)?>{re.escape(heading)}</h1>")
                self.assertIn('aria-label="Main navigation"', response.text)
                self.assertIn("CSE363 Cloud Computing", response.text)
                self.assertIn("/static/css/style.css", response.text)
                self.assertIn("/static/brand/dawak-logo.webp", response.text)
                self.assertIn("/static/brand/favicon.png", response.text)

    def test_health_and_static_work_without_database(self):
        with patch("shared.db.psycopg.connect", side_effect=AssertionError("Unexpected connection")):
            health = self.client.get("/health")
            self.assertEqual(health.status_code, 200)
            self.assertEqual(health.json, {"status": "healthy", "service": "dawak"})
            with self.client.get("/static/css/style.css") as css:
                self.assertEqual(css.status_code, 200)
                self.assertEqual(css.mimetype, "text/css")
                self.assertIn("--primary: #5425a5", css.text)
            for filename, mimetype in (("dawak-logo.webp", "image/webp"),
                                       ("dawak-symbol.webp", "image/webp"),
                                       ("favicon.png", "image/png")):
                with self.client.get(f"/static/brand/{filename}") as asset:
                    self.assertEqual(asset.status_code, 200)
                    self.assertEqual(asset.mimetype, mimetype)

    def test_protected_pages_require_database_role(self):
        pages = {"/pharmacy": "pharmacy", "/admin": "admin"}
        for path in pages:
            with self.subTest(path=path):
                response = self.client.get(path + "?user_id=1&role=admin",
                                           headers={"X-User-Role": "admin"})
                self.assertEqual(response.status_code, 401)
        self.set_user(7)
        connection = Mock()
        dashboard = {
            "pharmacy": {"name": "Test Pharmacy", "status": "approved"},
            "listings": [],
            "total_listings": 0,
            "quantity_on_hand": 0,
            "quantity_reserved": 0,
            "quantity_available": 0,
            "stale_listings": 0,
        }
        with patch("shared.security.get_db", return_value=connection):
            for path, allowed in pages.items():
                for role in ("pharmacy", "admin", "patient"):
                    with self.subTest(path=path, role=role):
                        connection.execute.return_value.fetchone.return_value = {"id": 7, "role": role}
                        if path == "/pharmacy" and role == allowed:
                            with patch("pharmacy.routes.service.dashboard_data", return_value=dashboard), \
                                 patch("pharmacy.routes.service.approved_medications", return_value=[]):
                                response = self.client.get(path)
                        elif path == "/admin" and role == allowed:
                            with patch("admin.routes.service.overview", return_value=[]):
                                response = self.client.get(path)
                        else:
                            response = self.client.get(path)
                        self.assertEqual(response.status_code, 200 if role == allowed else 403)
                        if role == allowed:
                            expected = "Test Pharmacy" if path == "/pharmacy" else "Administrator dashboard"
                            self.assertIn(expected, response.text)
            self.assertEqual(connection.execute.call_args.args[1], (7,))

    def test_stale_session_cannot_authorize_user(self):
        self.set_user(7)
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = None
        with patch("shared.security.get_db", return_value=connection):
            self.assertEqual(self.client.get("/admin").status_code, 401)
        with self.client.session_transaction() as state:
            self.assertNotIn("user_id", state)

    def test_shared_components_and_csrf(self):
        @self.app.get("/test-form")
        def test_form():
            flash("Example message")
            return render_template_string("""
                {% extends 'base.html' %}
                {% from 'components/ui.html' import csrf_field, search_field, card, status %}
                {% block content %}
                  {% call card('Example') %}
                    <form method="post">{{ csrf_field() }}{{ search_field('q', 'Medication') }}</form>
                    {{ status('Pending', 'warning') }}
                  {% endcall %}
                {% endblock %}
            """)

        @self.app.post("/test-form")
        def submit_form():
            return "", 204

        response = self.client.get("/test-form")
        self.assertEqual(response.status_code, 200)
        self.assertIn('type="search"', response.text)
        self.assertIn("status-warning", response.text)
        self.assertIn("Example message", response.text)
        with self.client.session_transaction() as state:
            token = state["_csrf_token"]
        self.assertIn(token, response.text)
        cookie = response.headers["Set-Cookie"]
        for flag in ("Secure", "HttpOnly", "SameSite=Lax"):
            self.assertIn(flag, cookie)
        self.assertEqual(self.client.post("/test-form").status_code, 400)
        self.assertEqual(self.client.post("/test-form", data={"_csrf_token": "wrong"}).status_code, 400)
        self.assertEqual(self.client.post("/test-form", data={"_csrf_token": token}).status_code, 204)
        self.assertEqual(self.client.post("/test-form", headers={"X-CSRF-Token": token}).status_code, 204)

    def test_session_rotation_and_password_helpers(self):
        with self.app.test_request_context():
            session["_csrf_token"] = "old token"
            sign_in(7)
            self.assertEqual(dict(session), {"user_id": 7})
            sign_out()
            self.assertFalse(session)
        password_hash = hash_password("synthetic-test-password")
        self.assertNotEqual(password_hash, "synthetic-test-password")
        self.assertTrue(verify_password(password_hash, "synthetic-test-password"))
        self.assertFalse(verify_password(password_hash, "wrong"))


@unittest.skipUnless(os.environ.get("DAWAK_TEST_DATABASE") == "1", "requires isolated seeded PostgreSQL")
class ApplicationDatabaseTests(ApplicationTestCase):
    def test_connection_reuse_transaction_rollback_and_close(self):
        with self.app.app_context():
            connection = get_db()
            self.assertIs(get_db(), connection)
            self.assertEqual(connection.execute("SELECT %s AS value", (42,)).fetchone(), {"value": 42})
            with transaction() as tx:
                tx.execute("CREATE TEMP TABLE dawak_transaction_check (value integer)")
                tx.execute("INSERT INTO dawak_transaction_check VALUES (%s)", (10,))
            with self.assertRaisesRegex(RuntimeError, "test rollback"):
                with transaction() as tx:
                    tx.execute("INSERT INTO dawak_transaction_check VALUES (%s)", (20,))
                    raise RuntimeError("test rollback")
            self.assertEqual(connection.execute("SELECT value FROM dawak_transaction_check").fetchall(),
                             [{"value": 10}])
        self.assertTrue(connection.closed)

    def test_seeded_admin_uses_database_role(self):
        with self.app.app_context():
            user = get_db().execute(
                "SELECT id FROM users WHERE email = %s", ("admin@dawak.example",)
            ).fetchone()
        self.assertIsNotNone(user)
        self.set_user(user["id"])
        self.assertEqual(self.client.get("/admin").status_code, 200)
        self.assertEqual(self.client.get("/pharmacy").status_code, 403)
