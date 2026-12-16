"""John's registration and session boundary checks. No AWS calls."""
import os
import unittest
from io import BytesIO
from unittest.mock import Mock, patch

from psycopg import OperationalError

from auth.documents import MAX_BYTES
from shared.db import get_db
from test_application import ApplicationTestCase


class DocumentTests(ApplicationTestCase):
    path = "/register/pharmacy"

    def setUp(self):
        super().setUp()
        self.store = Mock()
        self.store.put_private.return_value = "test-version"
        self.app.extensions["pharmacy_documents"] = self.store
        page = self.client.get(self.path)
        self.assertIn('enctype="multipart/form-data"', page.text)
        self.assertIn('name="document"', page.text)
        self.assertNotIn('name="document"', self.client.get("/register/patient").text)
        with self.client.session_transaction() as session:
            self.form = dict(
                _csrf_token=session["_csrf_token"], full_name="Demo Owner",
                email="documents@dawak.example", phone="01234567890",
                password="example passphrase", confirm_password="example passphrase",
                pharmacy_name="Demo", address="1 Main St", area="Central",
                pharmacy_phone="01234567890",
            )

    def submit(self, data=b"%PDF-1.7 synthetic %%EOF", name="license.pdf"):
        response = self.client.post(self.path, data={
            **self.form, "document": (BytesIO(data), name, "application/pdf")
        })
        response.request.input_stream.close()
        return response

    def test_reject_invalid_before_storage(self):
        with patch("auth.routes.transaction") as transaction:
            self.assertEqual(self.client.post(self.path, data=self.form).status_code, 400)
            self.assertEqual(self.submit(b"wrong").status_code, 400)
            self.assertEqual(self.submit(name="license.txt").status_code, 400)
            self.assertEqual(self.submit(b"x" * (MAX_BYTES + 1)).status_code, 400)
            self.assertEqual(self.submit(b"x" * (MAX_BYTES + 200000)).status_code, 413)
            transaction.assert_not_called()
        self.store.put_private.assert_not_called()

    def test_missing_adapter(self):
        del self.app.extensions["pharmacy_documents"]
        self.app.config["S3_BUCKET_NAME"] = "synthetic"
        with patch("auth.routes.transaction") as tx:
            page = self.client.get(self.path)
            self.assertEqual(page.status_code, 503)
            self.assertNotIn('name="document"', page.text)
            self.assertEqual(self.submit().status_code, 503)
            tx.assert_not_called()

    def test_only_one_expected_attachment(self):
        def pdf():
            return BytesIO(b"%PDF-1.7 synthetic %%EOF"), "demo.pdf", "application/pdf"

        with patch("auth.routes.transaction") as tx:
            for files in ({"document": [pdf(), pdf()]}, {"document": pdf(), "extra": pdf()}):
                result = self.client.post(self.path, data={**self.form, **files})
                self.assertEqual(result.status_code, 400)
            patient = self.client.post("/register/patient", data={**self.form, "document": pdf()})
            self.assertEqual(patient.status_code, 400)
            tx.assert_not_called()
        self.store.put_private.assert_not_called()

    def test_invalid_version_cannot_reach_database(self):
        with patch("auth.routes.transaction") as tx, self.assertLogs(self.app.logger, "ERROR"):
            self.store.put_private.return_value = "v1\x00"
            self.assertEqual(self.submit().status_code, 503)
            statements = [call.args[0] for call in tx.return_value.__enter__.return_value.execute.call_args_list]
            self.assertFalse(any("INSERT INTO pharmacy_documents" in sql for sql in statements))

    def test_commit_unknown_preserves_version_for_reconciliation(self):
        with patch("auth.routes.transaction") as tx, self.assertLogs(self.app.logger, "ERROR") as logs:
            tx.return_value.__exit__.side_effect = OperationalError("connection lost")
            self.assertEqual(self.submit().status_code, 503)
        self.store.delete_version.assert_not_called()
        self.assertIn("Reconcile verification commit", str(logs.output))

    @unittest.skipUnless(os.getenv("DAWAK_TEST_DATABASE") == "1", "requires isolated PostgreSQL")
    def test_version_link_and_duplicate(self):
        with self.app.app_context(), get_db().transaction(force_rollback=True):
            self.assertEqual(self.submit().status_code, 303)
            self.assertEqual(self.submit().status_code, 409)
            self.store.put_private.assert_called_once()
            key, data = self.store.put_private.call_args.args
            self.assertTrue(key.startswith("pharmacy-verification/"))
            self.assertNotIn("license", key)
            row = get_db().execute(
                """SELECT p.status, d.s3_object_key, d.s3_version_id FROM users u
                   JOIN pharmacies p ON p.user_id = u.id
                   JOIN pharmacy_documents d ON d.pharmacy_id = p.id WHERE u.email = %s""",
                (self.form["email"],),
            ).fetchone()
            self.assertEqual(row, dict(status="pending", s3_object_key=key, s3_version_id="test-version"))

    @unittest.skipUnless(os.getenv("DAWAK_TEST_DATABASE") == "1", "requires isolated PostgreSQL")
    def test_failed_writes(self):
        with self.app.app_context(), get_db().transaction(force_rollback=True):
            db = get_db()
            self.store.put_private.side_effect = TimeoutError()
            with self.assertLogs(self.app.logger, "ERROR"):
                self.assertEqual(self.submit().status_code, 503)
            self.store.put_private.side_effect = None
            self.store.put_private.return_value = "null"
            with self.assertLogs(self.app.logger, "ERROR"):
                self.assertEqual(self.submit().status_code, 503)
            self.store.put_private.return_value = "v2"
            db.execute("CREATE TEMP TABLE pharmacy_documents (LIKE public.pharmacy_documents INCLUDING ALL)")
            db.execute("ALTER TABLE pg_temp.pharmacy_documents ADD CHECK (document_type <> 'verification')")
            self.assertEqual(self.submit().status_code, 503)
            key = self.store.put_private.call_args.args[0]
            self.store.delete_version.assert_called_once_with(key, "v2")
            self.store.delete_version.side_effect = TimeoutError()
            with self.assertLogs(self.app.logger, "ERROR") as logs:
                self.assertEqual(self.submit().status_code, 503)
            self.assertIn("Retry verification cleanup", str(logs.output))
            self.assertIsNone(db.execute("SELECT id FROM users WHERE email=%s", (self.form["email"],)).fetchone())


@unittest.skipUnless(os.getenv("DAWAK_TEST_DATABASE") == "1", "requires isolated seeded PostgreSQL")
class SuspendedSessionTests(ApplicationTestCase):
    def test_no_reservation_or_stock_change(self):
        with self.app.app_context(), get_db().transaction(force_rollback=True):
            db = get_db()
            row = db.execute(
                """SELECT r.id, p.id AS pharmacy_id, p.user_id FROM reservations r
                   JOIN inventory_listings i ON i.id = r.inventory_listing_id
                   JOIN pharmacies p ON p.id = i.pharmacy_id
                   WHERE r.status = 'pending' AND p.name = 'Riverside Pharmacy'"""
            ).fetchone()
            self.assertIsNotNone(row)
            with self.client.session_transaction() as state:
                state.update(user_id=row["user_id"], _csrf_token="synthetic-token")
            db.execute("UPDATE pharmacies SET status='suspended' WHERE id=%s", (row["pharmacy_id"],))

            def snapshot():
                return (db.execute("SELECT * FROM reservations ORDER BY id").fetchall(),
                        db.execute("SELECT * FROM inventory_listings ORDER BY id").fetchall())

            before = snapshot()
            response = self.client.post(
                f"/reservations/manage/{row['id']}/confirm", data={"_csrf_token": "synthetic-token"}
            )
            self.assertEqual(response.status_code, 401)
            self.assertEqual(snapshot(), before)
            with self.client.session_transaction() as state:
                self.assertNotIn("user_id", state)
