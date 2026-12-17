"""Request-level verification using PostgreSQL and a synthetic document store."""
import os
import secrets
from io import BytesIO
from unittest import skipUnless
from unittest.mock import Mock

from flask import g, request_started

from shared.db import get_db
from test_application import ApplicationTestCase


DEMO_PASSWORD = "Dawak-demo-only-2026!"


def synthetic_pdf():
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 72 72] >>",
    ]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(b"xref\n0 4\n0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010} 00000 n \n".encode())
    pdf.extend(f"trailer\n<< /Root 1 0 R /Size 4 >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return BytesIO(pdf)


@skipUnless(os.getenv("DAWAK_TEST_DATABASE") == "1", "requires isolated seeded PostgreSQL")
class FinalWorkflows(ApplicationTestCase):
    def setUp(self):
        super().setUp()
        self.app.config["ALLOW_TEST_REGISTRATION_WITHOUT_DOCUMENT"] = False
        self.store = Mock()
        self.store.put_private.return_value = "synthetic-version"
        self.store.presign.return_value = "https://storage.example.invalid/synthetic"
        self.app.extensions["pharmacy_documents"] = self.store

        @request_started.connect_via(self.app)
        def reset_identity_cache(sender, **kwargs):
            # Each simulated request gets a fresh identity within the rollback fixture.
            g.pop("current_user", None)

    def login(self, email, password=DEMO_PASSWORD, expected=303):
        client = self.app.test_client()
        self.assertEqual(client.get("/login").status_code, 200)
        response = self.post(client, "/login", email=email, password=password)
        self.assertEqual(response.status_code, expected)
        return client

    def post(self, client, path, **data):
        with client.session_transaction() as state:
            state.setdefault("_csrf_token", "synthetic-csrf")
            data["_csrf_token"] = state["_csrf_token"]
        return client.post(path, data=data)

    def register(self):
        email = f"final-{secrets.token_hex(6)}@dawak.example"
        password = "final synthetic registration password"
        client = self.app.test_client()
        response = self.post(client, "/register/pharmacy", email=email, password=password,
                             confirm_password=password, full_name="Review Owner", phone="01234567890",
                             pharmacy_name="Integration Test Pharmacy", address="Review Street", area="Review Area",
                             pharmacy_phone="01234567891",
                             document=(synthetic_pdf(), "verification.pdf", "application/pdf"))
        response.request.input_stream.close()
        self.assertEqual(response.status_code, 303)
        return email, password

    def stock(self, listing):
        return tuple(get_db().execute("""
            SELECT quantity_on_hand, quantity_reserved, quantity_on_hand-quantity_reserved AS available
            FROM inventory_listings WHERE id=%s
        """, (listing,)).fetchone().values())

    def medication_fields(self):
        return dict(brand_name="Integration Fixture", generic_name="Synthetic generic", strength="4 mg",
                    dosage_form="Tablet", manufacturer="Fixture Maker", country_of_origin="Fixture Country")

    def test_registration_request_inventory_reservation_and_collection(self):
        with self.app.app_context(), get_db().transaction(force_rollback=True):
            db = get_db()
            email, password = self.register()
            profile = db.execute("""
                SELECT p.id, p.status, d.id AS document_id, d.s3_object_key, d.s3_version_id
                FROM users u JOIN pharmacies p ON p.user_id=u.id
                JOIN pharmacy_documents d ON d.pharmacy_id=p.id WHERE u.email=%s
            """, (email,)).fetchone()
            self.assertEqual((profile["status"], profile["s3_version_id"]), ("pending", "synthetic-version"))
            object_version = (profile["s3_object_key"], profile["s3_version_id"])
            self.assertRegex(object_version[0], r"^pharmacy-verification/[a-f0-9]{32}\.pdf$")
            self.store.put_private.assert_called_once()
            denied = self.login(email, password, expected=403)
            self.assertEqual(denied.get("/pharmacy").status_code, 401)

            admin = self.login("admin@dawak.example")
            patient = self.login("youssef@dawak.example")
            application = f"/admin/pharmacies/{profile['id']}"
            document = f"{application}/documents/{profile['document_id']}"
            self.assertEqual(patient.get(document).status_code, 403)
            self.assertEqual(self.app.test_client().get(document).status_code, 401)
            self.store.presign.assert_not_called()
            self.assertIn("Integration Test Pharmacy", admin.get("/admin/pharmacies?status=pending").text)
            self.assertIn("synthetic-version", admin.get(application).text)
            self.assertEqual(admin.get(document).location, self.store.presign.return_value)
            self.store.presign.assert_called_once_with(*object_version)
            self.assertEqual(admin.post(application + "/status", data={"action":"approve"}).status_code, 400)
            self.assertEqual(self.post(admin, application + "/status", action="approve").status_code, 409)
            self.assertEqual(self.post(admin, application + "/status", action="approve",
                                       reviewed_document=profile["document_id"]).status_code, 303)
            self.store.verify_version.assert_called_once_with(*object_version)
            pharmacy = self.login(email, password)
            self.assertEqual(pharmacy.get("/pharmacy").status_code, 200)

            fields = self.medication_fields()
            self.assertEqual(self.post(pharmacy, "/pharmacy/medication-requests", **fields).status_code, 303)
            self.assertEqual(self.post(pharmacy, "/pharmacy/medication-requests", **fields).status_code, 409)
            med = db.execute("SELECT * FROM medications WHERE brand_name=%s", (fields["brand_name"],)).fetchone()
            self.assertEqual((med["status"], med["requested_by_pharmacy_id"]), ("pending", profile["id"]))
            inventory = dict(medication_id=med["id"], price="17.50", quantity_on_hand=10)
            self.post(pharmacy, "/pharmacy/inventory", **inventory)
            self.assertIsNone(db.execute("SELECT id FROM inventory_listings WHERE medication_id=%s",
                                         (med["id"],)).fetchone())
            medpath = f"/admin/medications/{med['id']}"
            self.assertIn("Integration Test Pharmacy", admin.get("/admin/medications?status=pending").text)
            self.assertEqual(self.post(pharmacy, medpath + "/status", action="approve").status_code, 403)
            self.assertEqual(self.post(admin, medpath + "/status", action="approve").status_code, 303)
            self.assertIn(fields["brand_name"], pharmacy.get("/pharmacy").text)
            self.assertEqual(self.post(pharmacy, "/pharmacy/inventory", **inventory).status_code, 303)
            listing = db.execute("SELECT id FROM inventory_listings WHERE medication_id=%s",
                                 (med["id"],)).fetchone()["id"]
            self.assertEqual(self.stock(listing), (10, 0, 10))

            new = f"/reservations/new/{listing}"
            search = self.app.test_client().get("/search?q=Integration+Fixture")
            self.assertIn(new, search.text)
            self.assertEqual(self.post(patient, new, quantity=3).status_code, 303)
            self.assertEqual(self.stock(listing), (10, 0, 10))
            row = db.execute("SELECT id FROM reservations WHERE inventory_listing_id=%s",
                             (listing,)).fetchone()
            transition = f"/reservations/manage/{row['id']}"
            self.assertEqual(self.post(pharmacy, transition + "/confirm").status_code, 303)
            self.assertEqual(self.stock(listing), (10, 3, 7))
            edit = f"/pharmacy/inventory/{listing}"
            self.post(pharmacy, edit, price="18", quantity_on_hand=2)
            self.assertEqual(self.stock(listing), (10, 3, 7))
            self.post(pharmacy, edit, price="18", quantity_on_hand=10, quantity_reserved=0)
            self.assertEqual(self.stock(listing), (10, 3, 7))
            self.assertEqual(self.post(pharmacy, transition + "/complete").status_code, 303)
            self.assertEqual(self.stock(listing), (7, 0, 7))
            result = self.app.test_client().get("/search?q=Integration+Fixture").text
            self.assertIn(new, result)
            self.assertIn(">7</td>", result)
            self.assertIn(">7</td>", pharmacy.get("/pharmacy").text)

            other = self.login("riverside@dawak.example")
            self.post(other, edit, price="1", quantity_on_hand=1)
            self.assertEqual(self.stock(listing), (7, 0, 7))
            self.assertEqual(self.post(patient, new, quantity=1).status_code, 303)
            open_id = db.execute("SELECT max(id) AS id FROM reservations WHERE inventory_listing_id=%s",
                                 (listing,)).fetchone()["id"]
            self.post(pharmacy, f"/reservations/manage/{open_id}/confirm")
            self.assertEqual(self.stock(listing), (7, 1, 6))
            self.assertEqual(self.post(admin, application + "/status", action="suspend").status_code, 303)
            self.assertEqual(self.post(pharmacy, edit, price="1", quantity_on_hand=1).status_code, 401)
            self.assertEqual(self.stock(listing), (7, 1, 6))
            self.assertEqual(db.execute("SELECT status FROM reservations WHERE id=%s",
                                       (open_id,)).fetchone()["status"], "confirmed")
            history = db.execute("SELECT status,quantity,unit_price FROM reservations WHERE id=%s",
                                 (row["id"],)).fetchone()
            self.assertEqual((history["status"], history["quantity"], str(history["unit_price"])),
                             ("completed", 3, "17.50"))

    def test_admin_validation_catalog_and_rejections(self):
        with self.app.app_context(), get_db().transaction(force_rollback=True):
            db = get_db()
            admin = self.login("admin@dawak.example")
            patient = self.login("youssef@dawak.example")
            self.assertEqual(admin.get("/admin").status_code, 200)
            self.assertEqual(patient.get("/admin/medications").status_code, 403)
            self.assertEqual(self.post(admin, "/admin/medications/new").status_code, 400)
            fields = self.medication_fields()
            self.assertEqual(self.post(admin, "/admin/medications/new", **fields).status_code, 303)
            self.assertEqual(self.post(admin, "/admin/medications/new", **fields).status_code, 409)
            row = db.execute("SELECT id,status FROM medications WHERE brand_name=%s",
                             (fields["brand_name"],)).fetchone()
            self.assertEqual(row["status"], "approved")
            location = f"/admin/medications/{row['id']}"
            self.assertEqual(self.post(admin, location + "/status", action="reject").status_code, 409)
            self.assertEqual(self.post(admin, location, **dict(fields, strength="5 mg")).status_code, 303)
            self.assertIn("5 mg", admin.get(location).text)
            self.assertEqual(self.post(admin, location + "/status", action="suspend").status_code, 303)
            self.assertEqual(self.post(admin, location + "/status", action="restore").status_code, 303)
            pharmacy = self.login("riverside@dawak.example")
            self.assertEqual(self.post(pharmacy, "/pharmacy/medication-requests",
                                       **dict(fields, brand_name="Rejection Fixture")).status_code, 303)
            req = db.execute("SELECT id FROM medications WHERE brand_name='Rejection Fixture'").fetchone()
            self.assertEqual(self.post(admin, f"/admin/medications/{req['id']}/status",
                                       action="reject").status_code, 303)
            pending = db.execute("SELECT id FROM pharmacies WHERE status='pending' ORDER BY id LIMIT 1").fetchone()
            status_path = f"/admin/pharmacies/{pending['id']}/status"
            foreign_doc = db.execute("""
                INSERT INTO pharmacy_documents (pharmacy_id, document_type, s3_object_key, s3_version_id)
                SELECT id, 'verification', 'synthetic-key', 'synthetic-version'
                FROM pharmacies WHERE status='approved' ORDER BY id LIMIT 1 RETURNING id
            """).fetchone()["id"]
            self.assertEqual(admin.get(f"/admin/pharmacies/{pending['id']}/documents/{foreign_doc}").status_code, 404)
            self.assertEqual(self.post(admin, status_path, action="approve",
                                       reviewed_document=foreign_doc).status_code, 409)
            self.assertEqual(self.post(admin, status_path, action="reject").status_code, 303)
            self.assertEqual(self.post(admin, status_path, action="approve").status_code, 409)

    def test_search_and_reservations_share_configured_freshness(self):
        with self.app.app_context(), get_db().transaction(force_rollback=True):
            db = get_db()
            result = db.execute("""
                UPDATE inventory_listings i SET last_verified_at=CURRENT_TIMESTAMP-interval '2 hours'
                FROM pharmacies p, medications m WHERE i.pharmacy_id=p.id AND i.medication_id=m.id
                AND p.name='Riverside Pharmacy' AND m.brand_name='Feverelle' RETURNING i.id
            """).fetchone()
            db.execute("""
                UPDATE inventory_listings SET last_verified_at=CURRENT_TIMESTAMP-interval '2 hours'
                WHERE pharmacy_id=(SELECT id FROM pharmacies WHERE name='Riverside Pharmacy')
            """)
            listing = f"/reservations/new/{result['id']}"
            public = self.app.test_client()
            patient = self.login("youssef@dawak.example")
            self.app.config["INVENTORY_FRESHNESS_HOURS"] = 1
            page = public.get("/search?q=Feverelle")
            self.assertNotIn(listing, page.text)
            self.assertNotIn('value="Maadi, Cairo"', page.text)
            self.assertIn("within the configured 1-hour window", page.text)
            self.assertEqual(self.post(patient, listing, quantity=1).status_code, 409)
            self.app.config["INVENTORY_FRESHNESS_HOURS"] = 3
            page = public.get("/search?q=Feverelle")
            self.assertIn(listing, page.text)
            self.assertIn('value="Maadi, Cairo"', page.text)
            self.assertEqual(self.post(patient, listing, quantity=1).status_code, 303)
