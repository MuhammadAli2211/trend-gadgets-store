import os
import unittest
from unittest.mock import patch

import app


class ProductCaptionTests(unittest.TestCase):
    def setUp(self):
        self.product = {
            "name": "LED Desk Lamp",
            "price": 1250,
            "description": "Rechargeable lamp with three light modes.",
            "product_url": "https://trend-gadgets-storefront.vercel.app/product/abc123",
        }

    def test_dashboard_handoff_url_prefills_product_caption_and_platform(self):
        from app import build_dashboard_handoff_url
        from urllib.parse import urlparse, parse_qs

        url = build_dashboard_handoff_url("abc123", "A caption & details", "instagram")
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        self.assertEqual(parsed.path, "/admin-dashboard/content/add")
        self.assertEqual(params["product"], ["abc123"])
        self.assertEqual(params["type"], ["caption"])
        self.assertEqual(params["platform"], ["instagram"])
        self.assertEqual(params["caption"], ["A caption & details"])

    def test_dashboard_handoff_rejects_unknown_platform(self):
        from app import build_dashboard_handoff_url
        from urllib.parse import urlparse, parse_qs

        params = parse_qs(urlparse(build_dashboard_handoff_url("abc123", "Draft", "other")).query)
        self.assertEqual(params["platform"], ["facebook"])

    @patch.dict(os.environ, {"WHATSAPP_NUMBER": "923001234567"})
    def test_caption_includes_price_whatsapp_and_product_link(self):
        caption = app.build_product_caption(self.product, "facebook")
        self.assertIn("LED Desk Lamp", caption)
        self.assertIn("Price: Rs. 1,250", caption)
        self.assertIn("https://wa.me/923001234567", caption)
        self.assertIn(self.product["product_url"], caption)
        self.assertNotIn("trend-gadgets-storefront.vercel.app\n", caption)

    @patch.dict(os.environ, {"WHATSAPP_NUMBER": ""}, clear=False)
    def test_missing_whatsapp_number_is_not_fabricated(self):
        caption = app.build_product_caption(self.product, "instagram")
        self.assertIn("Configure WHATSAPP_NUMBER in .env", caption)
        self.assertNotIn("https://wa.me/", caption)

    def test_instagram_caption_adds_platform_hashtags(self):
        caption = app.build_product_caption(self.product, "instagram")
        self.assertIn("#PakistanShopping #ShopOnline", caption)
        self.assertIn("\n\n", caption)


if __name__ == "__main__":
    unittest.main()
