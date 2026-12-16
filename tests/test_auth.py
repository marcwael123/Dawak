import os
import unittest
from unittest.mock import patch

from psycopg import OperationalError

from shared.db import get_db
from shared.security import verify_password
from test_application import ApplicationTestCase


@patch.dict(os.environ, {"S3_BUCKET_NAME": ""})
class RegistrationTests(ApplicationTestCase):
    path = "/register/patient"

    def setUp(self):
        super().setUp()
        page = self.client.get(self.path)
        self.assertEqual(page.status_code, 200)
        self.assertIn('name="_csrf_token"', page.text)
        with self.client.session_transaction() as session:
            self.form = {
                "_csrf_token": session["_csrf_token"],
                "full_name": " Test Patient ",
                "email": " TEST@example.org ",
                "phone": "+20 100 123 4567",
                "password": "example passphrase",
                "confirm_password": "example passphrase",
            }
        db = patch("shared.db.get_db")
        self.addCleanup(db.stop)
        self.execute = db.start().return_value.execute

    def test_registration(self):
        self.assertIn(self.path, self.client.get("/login").text)
        self.execute.return_value.fetchone.return_value = {"id": 1}
        response = self.client.post(self.path, data=dict(self.form, role="admin"))
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.location, "/login")
        self.assertIn("account has been created", self.client.get("/login").text)
        sql, params = self.execute.call_args.args
        self.assertEqual(params[4], "patient")
        self.assertEqual(params[:3], ("Test Patient", "test@example.org", self.form["phone"]))
        self.assertTrue(verify_password(params[3], self.form["password"]))

    def test_invalid_inputs_do_not_reach_database(self):
        for field, value in [
            ("email", "missing-domain"), ("full_name", " "), ("phone", "123"),
            ("confirm_password", "different"), ("_csrf_token", "invalid"),
        ]:
            with self.subTest(field=field):
                response = self.client.post(self.path, data={**self.form, field: value})
                self.assertEqual(response.status_code, 400)
                self.assertNotIn(self.form["password"], response.text)
        self.form.update(password="short", confirm_password="short")
        self.assertEqual(self.client.post(self.path, data=self.form).status_code, 400)
        self.execute.assert_not_called()

    def test_duplicate_email(self):
        self.execute.return_value.fetchone.return_value = None
        response = self.client.post(self.path, data=self.form)
        self.assertEqual(response.status_code, 409)
        self.assertIn("already registered", response.text)
        self.assertNotIn(self.form["password"], response.text)

    def test_database_failure(self):
        self.execute.side_effect = OperationalError("private connection details")
        response = self.client.post(self.path, data=self.form)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private connection details", response.text)

    def test_pharmacy_registration(self):
        path = "/register/pharmacy"
        self.assertIn(path, self.client.get("/login").text)
        self.assertIn("Pharmacy details", self.client.get(path).text)
        self.assertNotIn("Pharmacy details", self.client.get(self.path).text)
        self.execute.return_value.fetchone.return_value = {"id": 42}
        form = dict(self.form, pharmacy_name="Demo", area="Central", address="1 Main St",
                    pharmacy_phone="01234567890", role="admin", status="approved")
        response = self.client.post(path, data=form, follow_redirects=True)
        self.assertIn("pending admin approval", response.text)
        user, pharmacy = self.execute.call_args_list
        self.assertEqual(user.args[1][-1], "pharmacy")
        self.assertIn("'pending'", pharmacy.args[0])
        self.assertEqual(pharmacy.args[1], (42, "Demo", "1 Main St", "Central", "01234567890"))
        with self.client.session_transaction() as session:
            self.assertNotIn("user_id", session)

    def test_invalid_pharmacy(self):
        form = dict(self.form, pharmacy_name="Demo", area="Central", address="1 Main St",
                    pharmacy_phone="01234567890")
        for key, value in [("pharmacy_name", " "), ("address", ""), ("area", "x" * 101),
                           ("pharmacy_phone", "abc"), ("_csrf_token", "")]:
            with self.subTest(key=key):
                response = self.client.post("/register/pharmacy", data={**form, key: value})
                self.assertEqual(response.status_code, 400)
                self.assertNotIn(form["password"], response.text)
        self.execute.assert_not_called()

    def test_duplicate_skips_pharmacy_insert(self):
        self.execute.return_value.fetchone.return_value = None
        form = dict(self.form, pharmacy_name="Demo", area="Central", address="1 Main St",
                    pharmacy_phone="01234567890")
        response = self.client.post("/register/pharmacy", data=form)
        self.assertEqual(response.status_code, 409)
        self.execute.assert_called_once()


@unittest.skipUnless(os.getenv("DAWAK_TEST_DATABASE") == "1", "requires isolated PostgreSQL")
@patch.dict(os.environ, {"S3_BUCKET_NAME": ""})
class RegistrationDatabaseTests(ApplicationTestCase):
    def test_insert_and_duplicate(self):
        path = "/register/patient"
        self.client.get(path)
        with self.client.session_transaction() as state:
            token = state["_csrf_token"]
        form = dict(
            full_name="Test Patient", email="Example@EXAMPLE.org", phone="01234567890",
            password="test passphrase", confirm_password="test passphrase", _csrf_token=token,
        )
        with self.app.app_context():
            db = get_db()
            db.execute("CREATE TEMP TABLE users (LIKE public.users INCLUDING ALL)")
            with patch("shared.db.get_db", return_value=db):
                self.assertEqual(self.client.post(path, data=form).status_code, 303)
                form["email"] = "example@example.org"
                self.assertEqual(self.client.post(path, data=form).status_code, 409)
            rows = db.execute("SELECT email, role, password_hash FROM pg_temp.users").fetchall()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["role"], "patient")
            self.assertEqual(rows[0]["email"], form["email"])
            self.assertTrue(verify_password(rows[0]["password_hash"], form["password"]))

    def test_pharmacy_rollback_and_pending_status(self):
        path = "/register/pharmacy"
        self.client.get(path)
        with self.client.session_transaction() as state:
            token = state["_csrf_token"]
        form = dict(
            full_name="Test Owner", email="owner@example.org", phone="01234567890",
            password="test passphrase", confirm_password="test passphrase", _csrf_token=token,
            pharmacy_name="Fail", area="Central", address="1 Main St", pharmacy_phone="01234567890",
        )
        with self.app.app_context():
            db = get_db()
            db.execute("CREATE TEMP TABLE users (LIKE public.users INCLUDING ALL)")
            db.execute("CREATE TEMP TABLE pharmacies (LIKE public.pharmacies INCLUDING ALL)")
            db.execute("ALTER TABLE pg_temp.pharmacies ADD CHECK (name <> 'Fail')")
            self.assertEqual(self.client.post(path, data=form).status_code, 503)
            self.assertIsNone(db.execute("SELECT id FROM pg_temp.users").fetchone())
            form["pharmacy_name"] = "Demo"
            self.assertEqual(self.client.post(path, data=form).status_code, 303)
            row = db.execute(
                "SELECT role, status FROM pg_temp.users u JOIN pg_temp.pharmacies p ON p.user_id = u.id"
            ).fetchone()
            self.assertEqual(row, {"role": "pharmacy", "status": "pending"})
