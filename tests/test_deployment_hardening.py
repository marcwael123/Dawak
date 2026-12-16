"""Deployment checks. Integration fixtures require disposable PostgreSQL databases."""
import os
import secrets
from unittest import TestCase, skipUnless
from unittest.mock import patch

import psycopg
from psycopg import errors, sql

from app import create_app
from shared.security import verify_password


class HealthTests(TestCase):
    def setUp(self):
        self.app = create_app({"TESTING": True, "SECRET_KEY": secrets.token_hex(32)})
        self.client = self.app.test_client()

    def test_liveness_does_not_connect_to_postgresql(self):
        with patch("shared.db.connect", side_effect=AssertionError("Unexpected database connection")):
            self.assertEqual(self.client.get("/health").json["status"], "healthy")

    def test_readiness_hides_database_failure_details(self):
        with patch("shared.db.get_db", side_effect=psycopg.OperationalError("sensitive connection detail")):
            response = self.client.get("/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json, {"status": "unavailable"})

    def test_trusted_hosts_rejects_untrusted_host_headers(self):
        self.app.config["TRUSTED_HOSTS"] = ["dawak.example", "127.0.0.1"]
        self.assertEqual(self.client.get("/health", headers={"Host": "dawak.example"}).status_code, 200)
        self.assertEqual(self.client.get("/health", headers={"Host": "127.0.0.1:5000"}).status_code, 200)
        response = self.client.get("/health", headers={
            "Host": "other.example", "X-Forwarded-Host": "dawak.example",
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json, {"error": "Invalid request host."})

    def test_runtime_has_no_bootstrap_credentials_fallback(self):
        self.app.config.update(TESTING=False, POSTGRES_USER="operator", POSTGRES_PASSWORD="fixture")
        with patch("shared.db.psycopg.connect") as driver:
            self.assertEqual(self.client.get("/ready").status_code, 503)
            driver.assert_not_called()


@skipUnless(os.getenv("DAWAK_TEST_HARDENING") == "1", "requires disposable deployment test databases")
class DatabaseHardeningTests(TestCase):
    def setUp(self):
        self.user = "dawak_app"
        self.password = os.environ["DAWAK_TEST_RUNTIME_PASSWORD"]
        self.operator = os.environ["POSTGRES_USER"]
        self.operator_password = os.environ["POSTGRES_PASSWORD"]
        self.app = create_app({
            "SECRET_KEY": secrets.token_hex(32),
            "DB_APP_USER": self.user,
            "DB_APP_PASSWORD": self.password,
        })

    def connect(self, dbname, user, password):
        return psycopg.connect(
            host=self.app.config["DB_HOST"], port=self.app.config["DB_PORT"],
            dbname=dbname, user=user, password=password, connect_timeout=2, autocommit=True,
        )

    def test_runtime_readiness_against_initialized_and_empty_databases(self):
        client = self.app.test_client()
        response = client.get("/ready")
        self.assertEqual((response.status_code, response.json), (200, {"status": "ready"}))
        self.app.config["POSTGRES_DB"] = "dawak_uninitialized"
        response = client.get("/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(client.get("/health").status_code, 200)
        self.app.config["DB_HOST"] = "127.0.0.1"
        self.app.config["DB_PORT"] = "1"
        self.assertEqual(client.get("/ready").status_code, 503)

    def test_runtime_cannot_execute_database_administration_or_write_admin_users(self):
        with self.connect(self.app.config["POSTGRES_DB"], self.user, self.password) as connection:
            self.assertEqual(connection.execute("""
                SELECT rolsuper, rolcreatedb, rolcreaterole, rolbypassrls
                FROM pg_roles WHERE rolname=current_user
            """).fetchone(), (False, False, False, False))
            statements = (
                "CREATE TABLE public.forbidden(a integer)",
                "CREATE TEMP TABLE forbidden(a integer)",
                "CREATE ROLE forbidden",
                "ALTER TABLE public.users DISABLE ROW LEVEL SECURITY",
                sql.SQL("SET ROLE {}").format(sql.Identifier(self.operator)),
                "DELETE FROM reservations WHERE false",
                "UPDATE users SET role='admin' WHERE false",
                "UPDATE pharmacy_documents SET s3_version_id='bad' WHERE false",
                "UPDATE reservations SET unit_price=1 WHERE false",
                """INSERT INTO users(full_name,email,password_hash,phone,role)
                   VALUES ('Fixture','forbidden@dawak.example','synthetic','01234567890','admin')""",
            )
            for statement in statements:
                with self.subTest(statement=statement), self.assertRaises(errors.InsufficientPrivilege):
                    connection.execute(statement)

    def test_first_admin_requires_operator_and_only_works_once(self):
        self.app.config["POSTGRES_DB"] = "dawak_bootstrap"
        email = f"bootstrap-{secrets.token_hex(5)}@dawak.example"
        password = "synthetic-password-" + secrets.token_hex(12)
        args = ["bootstrap-admin", "--email", email, "--full-name", "Fixture Admin",
                "--phone", "01234567890", "--db-user"]
        runner = self.app.test_cli_runner()

        denied = runner.invoke(args=args + [self.user])
        self.assertEqual(denied.exit_code, 1)
        self.assertIn("runtime database role cannot", denied.output)

        inputs = f"{self.operator_password}\n{password}\n{password}\n"
        with self.connect("dawak_bootstrap", self.operator, self.operator_password) as connection:
            try:
                created = runner.invoke(args=args + [self.operator], input=inputs)
                self.assertEqual(created.exit_code, 0, created.output)
                row = connection.execute("SELECT role,password_hash FROM users WHERE email=%s", (email,)).fetchone()
                self.assertEqual(row[0], "admin")
                self.assertTrue(verify_password(row[1], password))
                self.assertNotIn(password, created.output)
                self.assertNotIn(self.operator_password, created.output)
                again = runner.invoke(args=args + [self.operator], input=inputs)
                self.assertEqual(again.exit_code, 1)
                self.assertIn("administrator already exists", again.output)
                self.assertEqual(connection.execute("SELECT count(*) FROM users WHERE role='admin'").fetchone(), (1,))
            finally:
                connection.execute("DELETE FROM users WHERE email=%s", (email,))
