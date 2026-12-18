import os
import secrets
from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless

from shared.db import get_db, transaction
from shared.security import hash_password
from test_application import ApplicationTestCase


class PharmacyDashboardAccessTests(ApplicationTestCase):
    def test_dashboard_requires_authenticated_pharmacy_role(self):
        self.assertEqual(self.client.get("/pharmacy").status_code, 401)


@skipUnless(os.environ.get("DAWAK_TEST_DATABASE") == "1", "requires isolated PostgreSQL")
class PharmacyDashboardTests(ApplicationTestCase):
    def setUp(self):
        super().setUp()
        suffix = secrets.token_hex(6)
        self.freshness_hours = 24
        self.app.config["INVENTORY_FRESHNESS_HOURS"] = self.freshness_hours
        with self.app.app_context(), transaction() as connection:
            self.users = {}
            for label in ("One", "Two", "No Profile", "Patient"):
                email = f"dashboard-{label.lower().replace(' ', '-')}-{suffix}@dawak.example"
                role = "patient" if label == "Patient" else "pharmacy"
                self.users[label] = connection.execute("""
                    INSERT INTO users (full_name, email, password_hash, phone, role)
                    VALUES (%s, %s, %s, 'DEMO', %s) RETURNING id
                """, (f"Dashboard {label}", email, hash_password(secrets.token_hex(12)), role)).fetchone()["id"]
            self.pharmacies = {}
            for label in ("One", "Two"):
                self.pharmacies[label] = connection.execute("""
                    INSERT INTO pharmacies (user_id, name, address, area, phone, status)
                    VALUES (%s, %s, 'Fixture address', 'Fixture area', 'DEMO', %s) RETURNING id
                """, (self.users[label], f"Dashboard Pharmacy {label}", "approved")).fetchone()["id"]
            self.medications = []
            for brand in ("Fresh Fixture", "Stale Fixture", "Other Fixture"):
                self.medications.append(connection.execute("""
                    INSERT INTO medications (brand_name, generic_name, strength, dosage_form,
                                            manufacturer, country_of_origin, status)
                    VALUES (%s, %s, '10 mg', 'Tablet', 'Fixture maker', 'Fixture country', 'approved')
                    RETURNING id
                """, (brand, brand + " generic")).fetchone()["id"])
            self.listings = []
            for medication_id, pharmacy_label, price, on_hand, reserved, age in (
                (self.medications[0], "One", Decimal("10.25"), 10, 3, "2 hours"),
                (self.medications[1], "One", Decimal("20.00"), 5, 1, "30 hours"),
                (self.medications[2], "Two", Decimal("99.00"), 100, 0, "1 hour"),
            ):
                self.listings.append(connection.execute("""
                    INSERT INTO inventory_listings (pharmacy_id, medication_id, price,
                                                    quantity_on_hand, quantity_reserved, last_verified_at)
                    VALUES (%s, %s, %s, %s, %s, CURRENT_TIMESTAMP - %s::interval)
                    RETURNING id
                """, (self.pharmacies[pharmacy_label], medication_id, price, on_hand, reserved, age)).fetchone()["id"])
        self.addCleanup(self.remove_fixtures)

    def remove_fixtures(self):
        with self.app.app_context(), transaction() as connection:
            connection.execute("DELETE FROM inventory_listings WHERE pharmacy_id = ANY(%s)", (list(self.pharmacies.values()),))
            connection.execute("DELETE FROM pharmacies WHERE id = ANY(%s)", (list(self.pharmacies.values()),))
            connection.execute("DELETE FROM medications WHERE id = ANY(%s)", (self.medications,))
            connection.execute("DELETE FROM users WHERE id = ANY(%s)", (list(self.users.values()),))

    def client_as(self, label):
        client = self.app.test_client()
        with client.session_transaction() as state:
            state["user_id"] = self.users[label]
            state["_csrf_token"] = "test-token"
        return client

    def query(self, statement, params=()):
        with self.app.app_context():
            return get_db().execute(statement, params).fetchall()

    def test_dashboard_shows_only_own_inventory_and_correct_totals(self):
        response = self.client_as("One").get("/pharmacy")
        self.assertEqual(response.status_code, 200)
        for expected in ("Dashboard Pharmacy One", "Approved", "2", "15", "4", "11", "1",
                         "Fresh Fixture", "Stale Fixture", "Fresh", "Stale"):
            self.assertIn(expected, response.text)
        self.assertNotIn("99.00", response.text)

    def test_empty_inventory_for_an_approved_pharmacy(self):
        with self.app.app_context(), transaction() as connection:
            connection.execute("DELETE FROM inventory_listings WHERE pharmacy_id = %s", (self.pharmacies["Two"],))
        empty_response = self.client_as("Two").get("/pharmacy")
        self.assertEqual(empty_response.status_code, 200)
        self.assertIn("No inventory listings", empty_response.text)
        self.assertIn("0", empty_response.text)

    def test_missing_pharmacy_record_is_safe(self):
        missing_response = self.client_as("No Profile").get("/pharmacy")
        self.assertEqual(missing_response.status_code, 401)

    def test_pharmacy_with_no_listings_cannot_see_another_pharmacy_inventory(self):
        with self.app.app_context(), transaction() as connection:
            connection.execute("DELETE FROM inventory_listings WHERE pharmacy_id = %s", (self.pharmacies["One"],))
        response = self.client_as("One").get("/pharmacy")
        self.assertEqual(response.status_code, 200)
        self.assertIn("No inventory listings", response.text)
        self.assertNotIn("99.00", response.text)

    def test_viewing_dashboard_does_not_refresh_verification_time(self):
        before = self.query("SELECT last_verified_at FROM inventory_listings WHERE id = %s", (self.listings[1],))[0]["last_verified_at"]
        response = self.client_as("One").get("/pharmacy")
        after = self.query("SELECT last_verified_at FROM inventory_listings WHERE id = %s", (self.listings[1],))[0]["last_verified_at"]
        self.assertEqual(response.status_code, 200)
        self.assertEqual(after, before)

    def test_add_listing_succeeds_and_duplicate_is_rejected(self):
        with self.app.app_context(), transaction() as connection:
            medication_id = connection.execute("""
                INSERT INTO medications (brand_name, generic_name, strength, dosage_form,
                                        manufacturer, country_of_origin, status)
                VALUES ('New Fixture', 'New Generic', '20 mg', 'Capsule',
                        'Fixture maker', 'Fixture country', 'approved') RETURNING id
            """).fetchone()["id"]
            self.medications.append(medication_id)
        client = self.client_as("One")
        response = client.post("/pharmacy/inventory", data={
            "_csrf_token": "test-token", "medication_id": medication_id,
            "price": "15.50", "quantity_on_hand": "8",
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Medication added to inventory", response.text)
        listing = self.query("""
            SELECT price, quantity_on_hand, quantity_reserved, last_verified_at
            FROM inventory_listings WHERE pharmacy_id = %s AND medication_id = %s
        """, (self.pharmacies["One"], medication_id))[0]
        self.assertEqual(listing["price"], Decimal("15.50"))
        self.assertEqual((listing["quantity_on_hand"], listing["quantity_reserved"]), (8, 0))
        now = self.query("SELECT clock_timestamp() AS now")[0]["now"]
        self.assertLessEqual(listing["last_verified_at"], now)
        self.assertGreaterEqual(listing["last_verified_at"], now - timedelta(seconds=10))
        duplicate = client.post("/pharmacy/inventory", data={
            "_csrf_token": "test-token", "medication_id": medication_id,
            "price": "15.50", "quantity_on_hand": "8",
        }, follow_redirects=True)
        self.assertIn("already in your inventory", duplicate.text)

    def test_inventory_input_validation_rejects_negative_values(self):
        client = self.client_as("One")
        for price, quantity in (("-1", "2"), ("1.239", "2"), ("1.00", "-1"), ("100000000", "2")):
            with self.subTest(price=price, quantity=quantity):
                response = client.post("/pharmacy/inventory", data={
                    "_csrf_token": "test-token", "medication_id": self.medications[2],
                    "price": price, "quantity_on_hand": quantity,
                }, follow_redirects=True)
                self.assertEqual(response.status_code, 200)
                self.assertIn("non-negative", response.text)
        self.assertEqual(self.query("SELECT count(*) AS n FROM inventory_listings WHERE pharmacy_id = %s AND medication_id = %s",
                                    (self.pharmacies["One"], self.medications[2]))[0]["n"], 0)

    def test_update_changes_price_and_stock_but_not_reserved_and_refreshes_timestamp(self):
        listing_id = self.listings[0]
        old_verified = self.query("""
            UPDATE inventory_listings SET last_verified_at = CURRENT_TIMESTAMP - interval '72 hours'
            WHERE id = %s RETURNING last_verified_at
        """, (listing_id,))[0]["last_verified_at"]
        response = self.client_as("One").post(f"/pharmacy/inventory/{listing_id}", data={
            "_csrf_token": "test-token", "price": "11.75", "quantity_on_hand": "9",
            "quantity_reserved": "0",
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Inventory updated and verified", response.text)
        row = self.query("""
            SELECT price, quantity_on_hand, quantity_reserved, last_verified_at
            FROM inventory_listings WHERE id = %s
        """, (listing_id,))[0]
        self.assertEqual((row["price"], row["quantity_on_hand"], row["quantity_reserved"]),
                         (Decimal("11.75"), 9, 3))
        self.assertGreater(row["last_verified_at"], old_verified)

    def test_update_rejects_stock_below_reserved_and_other_pharmacy_listing(self):
        owner = self.client_as("One")
        too_low = owner.post(f"/pharmacy/inventory/{self.listings[0]}", data={
            "_csrf_token": "test-token", "price": "10.25", "quantity_on_hand": "2",
        }, follow_redirects=True)
        self.assertIn("below the reserved quantity", too_low.text)
        other = owner.post(f"/pharmacy/inventory/{self.listings[2]}", data={
            "_csrf_token": "test-token", "price": "1.00", "quantity_on_hand": "1",
        }, follow_redirects=True)
        self.assertIn("Inventory listing was not found", other.text)
        row = self.query("SELECT price, quantity_on_hand, quantity_reserved FROM inventory_listings WHERE id = %s",
                         (self.listings[2],))[0]
        self.assertEqual((row["price"], row["quantity_on_hand"], row["quantity_reserved"]),
                         (Decimal("99.00"), 100, 0))

    def test_inventory_routes_require_pharmacy_role_and_csrf(self):
        self.assertEqual(self.client.post("/pharmacy/inventory").status_code, 400)
        self.assertEqual(self.client.post(f"/pharmacy/inventory/{self.listings[0]}").status_code, 400)
        wrong_role = self.client_as("Patient").post("/pharmacy/inventory", data={
            "_csrf_token": "test-token", "medication_id": self.medications[2],
            "price": "1", "quantity_on_hand": "1",
        })
        self.assertEqual(wrong_role.status_code, 403)
        before = self.query("SELECT count(*) AS total FROM inventory_listings")
        missing = self.client_as("No Profile").post("/pharmacy/inventory", data={
            "_csrf_token": "test-token", "medication_id": self.medications[2],
            "price": "1", "quantity_on_hand": "1",
        }, follow_redirects=True)
        self.assertEqual(missing.status_code, 401)
        self.assertIn("Sign in to view this page.", missing.text)
        self.assertEqual(self.query("SELECT count(*) AS total FROM inventory_listings"), before)
