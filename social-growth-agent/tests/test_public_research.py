import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app


class PublicProspectResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        app.DB_PATH = Path(self.temp_dir.name) / "research.db"
        app.init_db()
        with app.db() as conn:
            conn.execute(
                "INSERT INTO products(product_id,name,category,tags,price,synced_at) VALUES(?,?,?,?,?,?)",
                ("p1", "Smart Mini Fan", "gadgets", '["portable fan"]', 1000, "test"),
            )

    def tearDown(self):
        self.temp_dir.cleanup()

    @patch.object(app, "search_public_web")
    def test_research_saves_relevant_public_group_and_page_once(self, search):
        search.return_value = [
            {"name": "Pakistan Gadget Group", "url": "https://www.facebook.com/groups/gadgetspk/",
             "notes": "Buy sell gadgets Pakistan community"},
            {"name": "Cart2Door Fan Page", "url": "https://www.facebook.com/cart2doorfan/",
             "notes": "Shop gadgets and portable fans"},
            {"name": "Cart2Door Instagram", "url": "https://www.instagram.com/cart2doorshop/", "notes": "Pakistan online shop"},
            {"name": "Invalid external", "url": "https://example.com/group", "notes": "not social"},
        ]
        result = app.discover_public_prospects(max_queries=1)
        self.assertGreaterEqual(result["queries"], 3)
        self.assertEqual(result["added"], 3)
        again = app.discover_public_prospects(max_queries=1)
        self.assertEqual(again["added"], 0)
        with app.db() as conn:
            rows = conn.execute("SELECT url,status,kind FROM prospects").fetchall()
        # Two unique Facebook URLs are retained; duplicate search hits are ignored.
        self.assertEqual(len(rows), 3)
        self.assertEqual(len({row["url"] for row in rows}), 3)
        self.assertTrue(all(row["status"] == "review" for row in rows))
        self.assertEqual({row["kind"] for row in rows}, {"group", "page"})
        self.assertTrue(any("instagram.com" in row["url"] for row in rows))
        self.assertTrue(any("/groups/" in row["url"] for row in rows))


if __name__ == "__main__":
    unittest.main()
