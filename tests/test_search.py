import secrets
import unittest
from unittest.mock import MagicMock, patch

from app import create_app


class SearchFeatureTests(unittest.TestCase):
    """Unit/route tests for public medication search without requiring a live DB."""

    def setUp(self):
        self.app = create_app({"TESTING": True, "SECRET_KEY": secrets.token_hex(32)})
        self.client = self.app.test_client()

    def _make_fake_db(self, areas=None, listings=None):
        fake_db = MagicMock()
        executed_queries = []

        def fake_execute(sql, params=None):
            executed_queries.append((sql, params))
            result = MagicMock()
            if "DISTINCT p.area" in sql:
                result.fetchall.return_value = [{"area": a} for a in (areas or [])]
            else:
                result.fetchall.return_value = listings if listings is not None else []
            return result

        fake_db.execute.side_effect = fake_execute
        return fake_db, executed_queries

    def test_public_search_renders_listings_and_query_rules(self):
        sample_listing = {
            "listing_id": 1,
            "medication_id": 10,
            "brand_name": "Augmentin",
            "generic_name": "Amoxicillin / Clavulanate",
            "strength": "1g",
            "dosage_form": "Tablets",
            "manufacturer": "GSK",
            "country_of_origin": "UK",
            "pharmacy_id": 5,
            "pharmacy_name": "El Shifa Pharmacy",
            "pharmacy_area": "Nasr City, Cairo",
            "pharmacy_address": "10 Abbas El Akkad",
            "pharmacy_phone": "01000000000",
            "price": "250.00",
            "quantity_on_hand": 10,
            "quantity_reserved": 2,
            "available_quantity": 8,
            "last_verified_at": "2026-12-15 10:00:00+00",
            "updated_at": "2026-12-15 10:00:00+00",
        }
        fake_db, executed_queries = self._make_fake_db(
            areas=["Nasr City, Cairo", "Maadi, Cairo"],
            listings=[sample_listing],
        )

        with patch("search.routes.get_db", return_value=fake_db):
            response = self.client.get("/search?q=Augmentin&area=Nasr+City")

        self.assertEqual(response.status_code, 200)
        self.assertIn("Augmentin", response.text)
        self.assertIn("El Shifa Pharmacy", response.text)
        self.assertIn("8", response.text)

        main_sql, main_params = executed_queries[-1]
        self.assertIn("m.status = 'approved'", main_sql)
        self.assertIn("p.status = 'approved'", main_sql)
        self.assertIn("make_interval(hours => %s)", main_sql)
        self.assertEqual(executed_queries[0][1], (48,))
        self.assertEqual(main_params[0], 48)
        self.assertIn("il.quantity_on_hand - il.quantity_reserved", main_sql)
        self.assertIn("%Augmentin%", main_params)
        self.assertIn("Nasr City, Cairo", main_params)
        self.assertIn('value="Nasr City, Cairo" selected', response.text)

    def test_shared_search_normalizes_known_area_aliases(self):
        from search.routes import search_listings

        fake_db, executed_queries = self._make_fake_db()
        with patch("search.routes.get_db", return_value=fake_db):
            for area, expected in (
                ("maadi", "Maadi, Cairo"),
                ("MAADI,Cairo", "Maadi, Cairo"),
                ("Dokki", "Dokki, Giza"),
                ("Nasr City", "Nasr City, Cairo"),
                ("Maadi, Other City", "Maadi, Other City"),
                ("Unknown District", "Unknown District"),
            ):
                with self.subTest(area=area):
                    search_listings("Feverelle", area, 48, limit=10)
                    self.assertEqual(executed_queries[-1][1], [48, "%Feverelle%", "%Feverelle%", expected, 10])

    def test_malformed_search_filters_return_bad_request(self):
        with patch("search.routes.get_db") as database:
            for field in ("q", "area"):
                self.assertEqual(self.client.get("/search", query_string={field: chr(0)}).status_code, 400)
            database.assert_not_called()

    def test_search_empty_state_when_no_matches(self):
        fake_db, _ = self._make_fake_db(areas=["Nasr City"], listings=[])

        with patch("search.routes.get_db", return_value=fake_db):
            response = self.client.get("/search?q=UnknownMed")

        self.assertEqual(response.status_code, 200)
        self.assertIn("No matching medications found.", response.text)


if __name__ == "__main__":
    unittest.main()