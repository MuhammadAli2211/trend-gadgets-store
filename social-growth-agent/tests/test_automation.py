import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app


class DailyAutomationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        app.DB_PATH = Path(self.temp_dir.name) / "automation.db"
        app.init_db()

    def tearDown(self):
        self.temp_dir.cleanup()

    def fake_sync(self):
        from datetime import datetime, timezone
        with app.db() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO products
                (product_id,name,description,price,category,tags,product_url,synced_at)
                VALUES(?,?,?,?,?,?,?,?)
            """, ("p1", "Test Product", "Test description", 500, "Gadgets",
                  "[]", "https://example.com/product/p1", datetime.now(timezone.utc).isoformat()))
        return {"synced": 1, "synced_at": "test"}

    @patch.object(app, "sync_products")
    def test_daily_run_creates_two_platform_handoffs_and_deduplicates(self, mocked_sync):
        mocked_sync.side_effect = self.fake_sync
        first = app.run_daily_automation()
        second = app.run_daily_automation()
        self.assertEqual(first["new_draft_handoffs"], 2)
        self.assertEqual(second["new_draft_handoffs"], 0)
        with app.db() as conn:
            rows = conn.execute("SELECT platform,status FROM generated_posts ORDER BY platform").fetchall()
        self.assertEqual([row["platform"] for row in rows], ["facebook", "instagram"])
        self.assertTrue(all(row["status"] == "ready_for_review" for row in rows))


if __name__ == "__main__":
    unittest.main()
