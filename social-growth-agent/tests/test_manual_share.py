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
            "New gadget available — order now", "https://example.com/product/1"
        )
        self.assertEqual(response.status_code, 303)
        self.assertIn("/share-kit/", response.headers["location"])
        with app.db() as conn:
            row = conn.execute("SELECT caption,post_url FROM manual_posts").fetchone()
        self.assertEqual(row["caption"], "New gadget available — order now")
        self.assertEqual(row["post_url"], "https://example.com/product/1")

    def test_manual_post_rejects_non_https_url(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException):
            app.create_manual_share_pack("A post", "http://example.com/post")


if __name__ == "__main__":
    unittest.main()
