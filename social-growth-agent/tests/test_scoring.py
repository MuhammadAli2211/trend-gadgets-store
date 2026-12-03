import tempfile
import unittest
from pathlib import Path

import app


class AudienceScoringTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        app.DB_PATH = Path(self.temp_dir.name) / "test.db"
        app.init_db()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_relevant_pakistan_shopping_group_scores_above_zero(self):
        score = app.score_prospect(
            "Karachi Mobile Accessories Buy Sell",
            "Pakistan online shopping deals community",
            "group",
        )
        self.assertGreater(score, 0)
        self.assertLessEqual(score, 100)

    def test_spam_signals_reduce_priority(self):
        normal = app.score_prospect("Karachi gadgets shopping", "Pakistan", "group")
        spam = app.score_prospect(
            "Karachi gadgets shopping", "Pakistan free followers follow for follow", "group"
        )
        self.assertLess(spam, normal)

    def test_score_is_bounded(self):
        score = app.score_prospect(
            "Pakistan Karachi Lahore gadgets electronics mobile accessories online shopping buy sell",
            "tech deals home gadgets stationery toys gifts kitchen products",
            "group",
        )
        self.assertGreaterEqual(score, 0)
        self.assertLessEqual(score, 100)


if __name__ == "__main__":
    unittest.main()
