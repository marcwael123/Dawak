"""Run the login SELECT queries on an isolated in-memory database."""
import sqlite3
from unittest.mock import patch

from psycopg import OperationalError

from shared.security import hash_password
from test_application import ApplicationTestCase


class LoginTests(ApplicationTestCase):
    password = "a synthetic password"

    @classmethod
    def setUpClass(cls):
        cls.digest = hash_password(cls.password)

    def setUp(self):
        super().setUp()
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE users(id INTEGER PRIMARY KEY, full_name TEXT, email TEXT,
                               role TEXT, password_hash TEXT);
            CREATE TABLE pharmacies(user_id INTEGER, status TEXT);
            INSERT INTO pharmacies VALUES (2, 'approved');
        """)
        for index, role in enumerate(["patient", "pharmacy", "admin"], 1):
            self.db.execute("INSERT INTO users VALUES (?, ?, ?, ?, ?)",
                            (index, "Demo", role + "@example.org", role, self.digest))
        for target in ("auth.routes.get_db", "shared.security.get_db"):
            db = patch(target)
            self.addCleanup(db.stop)
            db.start().return_value.execute.side_effect = self.query

    def query(self, sql, params):
        return self.db.execute(sql.replace("%s", "?"), params)

    def token(self):
        with self.client.session_transaction() as state:
            return state["_csrf_token"]

    def login(self, role, password=None):
        self.client.get("/login")
        return self.client.post("/login", data={
            "_csrf_token": self.token(), "email": f" {role.upper()}@example.org ",
            "password": self.password if password is None else password, "role": "admin",
        })

    @patch("pharmacy.routes.service.approved_medications", return_value=[])
    @patch("pharmacy.routes.service.dashboard_data", return_value={
        "pharmacy": {"name": "Demo pharmacy", "status": "approved"},
        "listings": [], "total_listings": 0, "quantity_on_hand": 0,
        "quantity_reserved": 0, "quantity_available": 0, "stale_listings": 0,
    })
    def test_role_destinations_and_navigation(self, dashboard, medications):
        for role, path, label in [("patient", "/search", "My reservations"),
                                  ("pharmacy", "/pharmacy", "Manage reservations"),
                                  ("admin", "/admin", "Admin dashboard")]:
            with self.subTest(role=role):
                self.client = self.app.test_client()
                result = self.login(role)
                self.assertEqual(result.status_code, 303)
                self.assertEqual(result.location, path)
                page = self.client.get(path)
                self.assertEqual(page.status_code, 200)
                self.assertIn(label, page.text)
                self.assertIn("Sign out", page.text)

    def test_wrong_credentials_and_invalid_form(self):
        self.assertEqual(self.client.post("/login").status_code, 400)
        self.assertEqual(self.login("patient", "").status_code, 400)
        for response in (self.login("unknown"), self.login("patient", "wrong-password")):
            self.assertEqual(response.status_code, 401)
            self.assertIn("Incorrect email or password.", response.text)
            self.assertNotIn("wrong-password", response.text)
        with self.client.session_transaction() as state:
            self.assertNotIn("user_id", state)

    def test_pharmacy_approval(self):
        for status in ("pending", "rejected", "suspended"):
            self.db.execute("UPDATE pharmacies SET status = ?", (status,))
            self.assertEqual(self.login("pharmacy").status_code, 403)
        self.db.execute("DELETE FROM pharmacies")
        self.assertEqual(self.login("pharmacy").status_code, 403)
        with self.client.session_transaction() as state:
            self.assertNotIn("user_id", state)

    def test_revoked_approval(self):
        self.assertEqual(self.login("pharmacy").status_code, 303)
        self.db.execute("UPDATE pharmacies SET status = 'suspended'")
        self.assertEqual(self.client.get("/reservations/manage").status_code, 401)
        with self.client.session_transaction() as state:
            self.assertNotIn("user_id", state)

    def test_session_rotation_and_logout(self):
        self.client.get("/login")
        old_token = self.token()
        self.login("patient")
        with self.client.session_transaction() as state:
            self.assertEqual(dict(state), {"user_id": 1})
        self.client.get("/search")
        self.assertNotEqual(old_token, self.token())
        self.assertEqual(self.client.get("/logout").status_code, 405)
        self.assertEqual(self.client.post("/logout", data={"_csrf_token": old_token}).status_code, 400)
        response = self.client.post("/logout", data={"_csrf_token": self.token()})
        self.assertEqual(response.status_code, 303)
        self.assertEqual(self.client.get("/reservations").status_code, 401)

    def test_database_unavailable(self):
        with patch("auth.routes.get_db", side_effect=OperationalError("private details")):
            result = self.login("patient")
        self.assertEqual(result.status_code, 503)
        self.assertNotIn("private details", result.text)
