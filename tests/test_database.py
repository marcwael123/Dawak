"""Integration tests for a development database loaded with database/seed.sql."""

import os
import unittest

import psycopg
from psycopg import errors
from werkzeug.security import check_password_hash


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.connection = psycopg.connect(
            host=os.environ["DB_HOST"],
            port=os.environ["DB_PORT"],
            dbname=os.environ["POSTGRES_DB"],
            user=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            connect_timeout=5,
        )
        self.addCleanup(self.connection.close)

    def rows(self, statement, params=None):
        return self.connection.execute(statement, params).fetchall()

    def test_postgresql_version_and_tables(self):
        version = int(self.rows("SHOW server_version_num")[0][0])
        self.assertEqual(version // 10000, 16)
        self.assertEqual(
            {name for (name,) in self.rows(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
            )},
            {"users", "pharmacies", "pharmacy_documents", "medications",
             "inventory_listings", "reservations"},
        )

    def test_primary_keys_and_identity(self):
        self.assertEqual(
            self.rows("""
                SELECT kcu.table_name, kcu.column_name, c.identity_generation
                FROM information_schema.table_constraints tc
                JOIN information_schema.key_column_usage kcu
                  USING (constraint_catalog, constraint_schema, constraint_name,
                         table_catalog, table_schema, table_name)
                JOIN information_schema.columns c
                  USING (table_catalog, table_schema, table_name, column_name)
                WHERE tc.table_schema = 'public' AND tc.constraint_type = 'PRIMARY KEY'
                ORDER BY kcu.table_name
            """),
            [(table, "id", "ALWAYS") for table in (
                "inventory_listings", "medications", "pharmacies",
                "pharmacy_documents", "reservations", "users",
            )],
        )

    def assert_rejected(self, exception, statement):
        with self.subTest(statement=statement):
            with self.assertRaises(exception), self.connection.transaction():
                self.connection.execute(statement)

    def test_foreign_keys(self):
        for table, column in (
            ("pharmacies", "user_id"),
            ("medications", "requested_by_pharmacy_id"),
            ("inventory_listings", "pharmacy_id"),
            ("inventory_listings", "medication_id"),
            ("reservations", "patient_id"),
            ("reservations", "inventory_listing_id"),
        ):
            self.assert_rejected(
                errors.ForeignKeyViolation,
                f"UPDATE {table} SET {column} = -1 WHERE id = (SELECT min(id) FROM {table})",
            )
        self.assert_rejected(errors.ForeignKeyViolation, """
            INSERT INTO pharmacy_documents (pharmacy_id, document_type, s3_object_key, s3_version_id)
            VALUES (-1, 'license', 'test-only', 'test-only')
        """)
        self.assert_rejected(errors.ForeignKeyViolation, """
            DELETE FROM inventory_listings
            WHERE id = (SELECT inventory_listing_id FROM reservations LIMIT 1)
        """)

    def test_unique_constraints(self):
        self.assert_rejected(errors.UniqueViolation, """
            INSERT INTO users (full_name, email, password_hash, phone, role)
            SELECT full_name, upper(email), password_hash, phone, role FROM users LIMIT 1
        """)
        self.assert_rejected(errors.UniqueViolation, """
            INSERT INTO pharmacies (user_id, name, address, area, phone)
            SELECT user_id, name, address, area, phone FROM pharmacies LIMIT 1
        """)
        self.assert_rejected(errors.UniqueViolation, """
            INSERT INTO inventory_listings (pharmacy_id, medication_id, price, quantity_on_hand)
            SELECT pharmacy_id, medication_id, price, quantity_on_hand FROM inventory_listings LIMIT 1
        """)

    def test_roles_and_statuses(self):
        self.assert_rejected(errors.CheckViolation, "UPDATE users SET role = 'unknown'")
        for table in ("pharmacies", "medications", "reservations"):
            self.assert_rejected(errors.CheckViolation, f"UPDATE {table} SET status = 'unknown'")

    def test_price_and_quantity_checks(self):
        for statement in (
            "UPDATE inventory_listings SET price = -0.01",
            "UPDATE inventory_listings SET price = 'NaN'",
            "UPDATE inventory_listings SET quantity_on_hand = -1",
            "UPDATE inventory_listings SET quantity_reserved = -1",
            "UPDATE inventory_listings SET quantity_reserved = quantity_on_hand + 1",
            "UPDATE inventory_listings SET quantity_on_hand = 0 WHERE quantity_reserved > 0",
            "UPDATE reservations SET unit_price = -0.01",
            "UPDATE reservations SET quantity = 0",
            "UPDATE reservations SET quantity = -1",
        ):
            self.assert_rejected(errors.CheckViolation, statement)

    def test_seed_data(self):
        self.assertEqual(self.rows("SELECT role, count(*) FROM users GROUP BY role ORDER BY role"),
                         [("admin", 1), ("patient", 3), ("pharmacy", 3)])
        self.assertTrue(all(check_password_hash(value, "Dawak-demo-only-2026!")
                            for (value,) in self.rows("SELECT password_hash FROM users")))
        self.assertEqual(self.rows("SELECT count(DISTINCT status) FROM pharmacies"), [(3,)])
        self.assertGreaterEqual(self.rows("SELECT count(*) FROM medications")[0][0], 8)
        self.assertEqual(self.rows("SELECT count(*) FROM pharmacy_documents"), [(0,)])
        self.assertEqual(self.rows("SELECT count(DISTINCT status) FROM reservations"), [(4,)])
        self.assertEqual(set(self.rows("""
            SELECT DISTINCT last_verified_at >= updated_at - INTERVAL '48 hours',
                            quantity_on_hand > quantity_reserved
            FROM inventory_listings
        """)), {(True, True), (True, False), (False, True)})
        self.assertEqual(self.rows("""
            SELECT i.id FROM inventory_listings i
            LEFT JOIN reservations r ON r.inventory_listing_id = i.id AND r.status = 'confirmed'
            GROUP BY i.id HAVING i.quantity_reserved <> COALESCE(SUM(r.quantity), 0)
        """), [])
        self.assertEqual(self.rows("""
            SELECT COUNT(*) FROM reservations r JOIN inventory_listings i
                ON i.id = r.inventory_listing_id
            WHERE r.status = 'completed' AND r.unit_price <> i.price
        """), [(1,)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
