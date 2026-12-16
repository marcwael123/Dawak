"""Reservation tests using real roles, sessions, and isolated PostgreSQL rows."""

import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest import skipUnless

from shared.db import get_db, transaction
from shared.security import hash_password
from test_application import ApplicationTestCase


class ReservationAccessTests(ApplicationTestCase):
    def test_anonymous_routes_and_csrf(self):
        for path in ("/reservations", "/reservations/new/1", "/reservations/manage"):
            self.assertEqual(self.client.get(path).status_code, 401)
        with self.client.session_transaction() as state:
            state["_csrf_token"] = "test-token"
        for path in ("/reservations/new/1", "/reservations/manage/1/confirm"):
            self.assertEqual(self.client.post(path).status_code, 400)
            self.assertEqual(
                self.client.post(path, data={"_csrf_token": "test-token"}).status_code, 401
            )
        self.assertEqual(self.client.get("/reservations/manage/1/confirm").status_code, 405)


@skipUnless(os.environ.get("DAWAK_TEST_DATABASE") == "1", "requires isolated PostgreSQL")
class ReservationTests(ApplicationTestCase):
    @classmethod
    def setUpClass(cls):
        cls.password_hash = hash_password(secrets.token_hex(16))

    def setUp(self):
        super().setUp()
        suffix = secrets.token_hex(6)
        with self.app.app_context(), transaction() as connection:
            self.users = {}
            for name, role in (
                ("Patient One", "patient"), ("Patient Two", "patient"),
                ("Pharmacy One", "pharmacy"), ("Pharmacy Two", "pharmacy"),
            ):
                row = connection.execute("""
                    INSERT INTO users (full_name, email, password_hash, phone, role)
                    VALUES (%s, %s, %s, %s, %s) RETURNING id
                """, (name, f"{name.replace(' ', '-').lower()}-{suffix}@dawak.example",
                      self.password_hash, "DEMO", role)).fetchone()
                self.users[name] = row["id"]
            self.medication = connection.execute("""
                INSERT INTO medications (brand_name, generic_name, strength, dosage_form,
                                         manufacturer, country_of_origin, status)
                VALUES ('Fixture medicine', 'Fixture generic', '5 mg', 'Tablet',
                        'Fixture manufacturer', 'Fixture country', 'approved') RETURNING id
            """).fetchone()["id"]
            self.pharmacies = {}
            self.listings = {}
            for name in ("Pharmacy One", "Pharmacy Two"):
                pharmacy = connection.execute("""
                    INSERT INTO pharmacies (user_id, name, address, area, phone, status)
                    VALUES (%s, %s, 'Fixture address', 'Fixture area', 'DEMO', 'approved')
                    RETURNING id
                """, (self.users[name], name)).fetchone()["id"]
                self.pharmacies[name] = pharmacy
                self.listings[name] = connection.execute("""
                    INSERT INTO inventory_listings (pharmacy_id, medication_id, price, quantity_on_hand)
                    VALUES (%s, %s, 12.50, 5) RETURNING id
                """, (pharmacy, self.medication)).fetchone()["id"]
        self.addCleanup(self.remove_fixtures)
        self.listing = self.listings["Pharmacy One"]

    def remove_fixtures(self):
        listings = list(self.listings.values())
        with self.app.app_context(), transaction() as connection:
            connection.execute("DELETE FROM reservations WHERE inventory_listing_id = ANY(%s)", (listings,))
            connection.execute("DELETE FROM inventory_listings WHERE id = ANY(%s)", (listings,))
            connection.execute("DELETE FROM pharmacies WHERE id = ANY(%s)", (list(self.pharmacies.values()),))
            connection.execute("DELETE FROM medications WHERE id = %s", (self.medication,))
            connection.execute("DELETE FROM users WHERE id = ANY(%s)", (list(self.users.values()),))

    def query(self, sql, params=()):
        with self.app.app_context():
            cursor = get_db().execute(sql, params)
            return cursor.fetchall() if cursor.description else None

    def client_as(self, name):
        client = self.app.test_client()
        with client.session_transaction() as state:
            state["user_id"] = self.users[name]
            state["_csrf_token"] = "test-token"
        return client

    def request_reservation(self, patient="Patient One", quantity=2, listing=None):
        return self.client_as(patient).post(
            f"/reservations/new/{listing or self.listing}",
            data={"quantity": quantity, "_csrf_token": "test-token"},
            follow_redirects=True,
        )

    def reservation(self, patient="Patient One", listing=None):
        return self.query("""
            SELECT id, quantity, unit_price, status FROM reservations
            WHERE inventory_listing_id = %s AND patient_id = %s ORDER BY id DESC
        """, (listing or self.listing, self.users[patient]))[0]

    def stock(self):
        return self.query("""
            SELECT quantity_on_hand, quantity_reserved FROM inventory_listings WHERE id = %s
        """, (self.listing,))[0]

    def action(self, reservation_id, action, pharmacy="Pharmacy One"):
        return self.client_as(pharmacy).post(
            f"/reservations/manage/{reservation_id}/{action}",
            data={"_csrf_token": "test-token"},
            follow_redirects=True,
        )

    def race(self, calls):
        barrier = Barrier(len(calls))

        def run(call):
            barrier.wait(timeout=5)
            return call().text

        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            return list(pool.map(run, calls))

    def test_patient_creates_pending_without_reserving_stock_and_keeps_price(self):
        patient = self.client_as("Patient One")
        page = patient.get(f"/reservations/new/{self.listing}")
        self.assertEqual(page.status_code, 200)
        for expected in ("Fixture medicine", "Pharmacy One", "12.50", "5 available", "_csrf_token"):
            self.assertIn(expected, page.text)
        response = self.request_reservation()
        self.assertIn("pending pharmacy confirmation", response.text)
        row = self.reservation()
        self.assertEqual((row["status"], row["quantity"], row["unit_price"]), ("pending", 2, Decimal("12.50")))
        self.assertEqual(self.stock(), {"quantity_on_hand": 5, "quantity_reserved": 0})
        self.query("UPDATE inventory_listings SET price = 30 WHERE id = %s", (self.listing,))
        self.assertIn("25.00", patient.get("/reservations").text)

    def test_invalid_quantities_and_insufficient_stock(self):
        for value in ("0", "-2", "1.5", "abc", "", "2147483648"):
            with self.subTest(value=value):
                response = self.request_reservation(quantity=value)
                self.assertEqual(response.status_code, 400)
                self.assertIn("positive whole number", response.text)
        response = self.request_reservation(quantity=6)
        self.assertEqual(response.status_code, 409)
        self.assertIn("Insufficient available stock", response.text)
        self.assertFalse(self.query("SELECT id FROM reservations WHERE inventory_listing_id = %s", (self.listing,)))

    def test_freshness_and_approval_checked_at_creation_and_confirmation(self):
        self.request_reservation()
        reservation_id = self.reservation()["id"]
        self.query("""
            UPDATE inventory_listings SET last_verified_at = CURRENT_TIMESTAMP - interval '49 hours'
            WHERE id = %s
        """, (self.listing,))
        self.assertEqual(self.request_reservation().status_code, 409)
        self.assertIn("Verify the inventory", self.action(reservation_id, "confirm").text)
        self.query("UPDATE inventory_listings SET last_verified_at = CURRENT_TIMESTAMP WHERE id = %s", (self.listing,))
        self.query("UPDATE pharmacies SET status = 'suspended' WHERE id = %s", (self.pharmacies["Pharmacy One"],))
        self.assertEqual(self.request_reservation().status_code, 404)
        before = (self.reservation(), self.stock())
        self.assertEqual(self.action(reservation_id, "confirm").status_code, 401)
        self.assertEqual((self.reservation(), self.stock()), before)
        self.query("UPDATE pharmacies SET status = 'approved' WHERE id = %s", (self.pharmacies["Pharmacy One"],))
        self.query("UPDATE medications SET status = 'pending' WHERE id = %s", (self.medication,))
        self.assertEqual(self.request_reservation().status_code, 404)
        self.assertIn("no longer approved", self.action(reservation_id, "confirm").text)
        self.assertEqual(self.reservation()["status"], "pending")
        self.assertEqual(self.stock()["quantity_reserved"], 0)

    def test_roles_and_ownership_cover_views_and_all_actions(self):
        self.request_reservation()
        self.request_reservation("Patient Two", quantity=3, listing=self.listings["Pharmacy Two"])
        reservation_id = self.reservation()["id"]
        first_patient = self.client_as("Patient One")
        first_pharmacy = self.client_as("Pharmacy One")
        self.assertEqual(first_patient.get("/reservations/manage").status_code, 403)
        self.assertEqual(first_pharmacy.get("/reservations").status_code, 403)
        self.assertEqual(first_pharmacy.get(f"/reservations/new/{self.listing}").status_code, 403)
        self.assertEqual(self.action(reservation_id, "confirm", "Patient One").status_code, 403)
        self.assertIn("Pharmacy One", first_patient.get("/reservations?patient_id=999").text)
        self.assertNotIn("Pharmacy Two", first_patient.get("/reservations").text)
        self.assertIn("Pharmacy Two", self.client_as("Patient Two").get("/reservations").text)
        self.assertNotIn("Patient Two", first_pharmacy.get("/reservations/manage").text)
        self.assertEqual(first_pharmacy.post(f"/reservations/manage/{reservation_id}/confirm").status_code, 400)
        for action in ("confirm", "reject", "complete"):
            self.assertEqual(self.action(reservation_id, action, "Pharmacy Two").status_code, 404)
        self.assertEqual(self.reservation()["status"], "pending")
        self.assertEqual(self.stock()["quantity_reserved"], 0)

    def test_confirm_and_complete_preserve_original_values_and_stock(self):
        self.request_reservation(quantity=2)
        reservation_id = self.reservation()["id"]
        self.query("UPDATE inventory_listings SET price = 30 WHERE id = %s", (self.listing,))
        replies = self.race([lambda: self.action(reservation_id, "confirm")] * 2)
        self.assertEqual(sum("Reservation confirmed." in reply for reply in replies), 1)
        self.assertEqual(sum("Only pending" in reply for reply in replies), 1)
        self.assertIn("Only pending", self.action(reservation_id, "reject").text)
        self.assertEqual(self.stock(), {"quantity_on_hand": 5, "quantity_reserved": 2})
        replies = self.race([lambda: self.action(reservation_id, "complete")] * 2)
        self.assertEqual(sum("Reservation completed." in reply for reply in replies), 1)
        self.assertEqual(sum("Only confirmed" in reply for reply in replies), 1)
        self.assertEqual(self.stock(), {"quantity_on_hand": 3, "quantity_reserved": 0})
        row = self.reservation()
        self.assertEqual((row["status"], row["quantity"], row["unit_price"]), ("completed", 2, Decimal("12.50")))

    def test_reject_and_invalid_transitions_do_not_change_stock(self):
        self.request_reservation()
        reservation_id = self.reservation()["id"]
        self.assertEqual(self.action(reservation_id, "cancel").status_code, 404)
        self.assertIn("Only confirmed", self.action(reservation_id, "complete").text)
        self.assertIn("Reservation rejected.", self.action(reservation_id, "reject").text)
        self.assertIn("Only pending", self.action(reservation_id, "confirm").text)
        self.assertEqual(self.reservation()["status"], "rejected")
        self.assertEqual(self.stock(), {"quantity_on_hand": 5, "quantity_reserved": 0})

    def test_concurrent_inventory_edit_and_confirmation_preserve_stock(self):
        self.request_reservation(quantity=3)
        reservation_id = self.reservation()["id"]

        def reduce_stock():
            return self.client_as("Pharmacy One").post(
                f"/pharmacy/inventory/{self.listing}",
                data={"_csrf_token": "test-token", "price": "12.50", "quantity_on_hand": "2"},
                follow_redirects=True,
            )

        self.race([reduce_stock, lambda: self.action(reservation_id, "confirm")])
        if self.reservation()["status"] == "confirmed":
            self.assertEqual(self.stock(), {"quantity_on_hand": 5, "quantity_reserved": 3})
        else:
            self.assertEqual(self.reservation()["status"], "pending")
            self.assertEqual(self.stock(), {"quantity_on_hand": 2, "quantity_reserved": 0})

    def test_concurrent_confirmation_prevents_overbooking(self):
        self.request_reservation(quantity=4)
        self.request_reservation("Patient Two", quantity=4)
        ids = [self.reservation(name)["id"] for name in ("Patient One", "Patient Two")]
        replies = self.race([lambda rid=rid: self.action(rid, "confirm") for rid in ids])
        self.assertEqual(sum("Reservation confirmed." in reply for reply in replies), 1)
        self.assertEqual(sum("Insufficient available stock. The reservation is still pending." in reply for reply in replies), 1)
        statuses = [self.reservation(name)["status"] for name in ("Patient One", "Patient Two")]
        self.assertCountEqual(statuses, ["confirmed", "pending"])
        self.assertEqual(self.stock(), {"quantity_on_hand": 5, "quantity_reserved": 4})
