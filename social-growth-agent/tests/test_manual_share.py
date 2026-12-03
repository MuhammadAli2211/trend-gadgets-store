import tempfile
import unittest
from pathlib import Path

import app


class ManualShareKitTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        app.DB_PATH = Path(self.temp_dir.name) / "manual-share.db"
        app.init_db()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_manual_post_creates_saved_share_pack(self):
        response = app.create_manual_share_pack(
            "New gadget available — order now", "https://example.com/product/1", ""
        )
        self.assertEqual(response.status_code, 303)
        self.assertIn("/share-kit/", response.headers["location"])
        with app.db() as conn:
            row = conn.execute("SELECT caption,post_url FROM manual_posts").fetchone()
        self.assertEqual(row["caption"], "New gadget available — order now")
        self.assertEqual(row["post_url"], "https://example.com/product/1")

    def test_manual_post_can_open_prefilled_content_studio_for_selected_product(self):
        with app.db() as conn:
            conn.execute(
                "INSERT INTO products(product_id,name,price,category,tags,product_url,synced_at) VALUES(?,?,?,?,?,?,?)",
                ("product-1", "Test Product", 100, "gadgets", "[]", "https://example.com/product", "test"),
            )
            conn.execute(
                "INSERT INTO prospects(name,url,kind,notes,score,status,created_at) VALUES(?,?,?,?,?,'review',?)",
                ("Gadget Group", "https://www.facebook.com/groups/gadgets/", "group", "Pakistan gadgets", 80, "test"),
            )
        response = app.create_manual_share_pack(
            "My manually written post", "https://example.com/post", "product-1"
        )
        self.assertEqual(response.status_code, 303)
        html = app.manual_share_pack(1).body.decode("utf-8")
        self.assertIn("Create Facebook draft in Cart2Door", html)
        self.assertIn("Create Instagram draft in Cart2Door", html)
        self.assertIn("Gadget Group", html)
        self.assertIn("facebook.com/groups/gadgets", html)

    def test_manual_post_rejects_non_https_url(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException):
            app.create_manual_share_pack("A post", "http://example.com/post")


    def test_each_researched_destination_opens_and_copies_the_post(self):
        with app.db() as conn:
            conn.execute(
                "INSERT INTO prospects(name,url,kind,notes,score,status,created_at) VALUES(?,?,?,?,?,'review',?)",
                ("Relevant Group", "https://www.facebook.com/groups/relevant/", "group", "Gadgets Pakistan", 88, "test"),
            )
        response = app.create_manual_share_pack(
            "New gadget — order now", "https://example.com/product/2", ""
        )
        self.assertEqual(response.status_code, 303)
        html = app.manual_share_pack(1).body.decode("utf-8")
        self.assertIn("Open + copy post", html)
        self.assertIn("openDestinationAndCopy(this)", html)
        self.assertIn("https://www.facebook.com/groups/relevant/", html)
        self.assertIn("navigator.clipboard.writeText(caption)", html)
        self.assertIn("https://example.com/product/2", html)
        self.assertIn("paste", html.lower())


if __name__ == "__main__":
    unittest.main()
