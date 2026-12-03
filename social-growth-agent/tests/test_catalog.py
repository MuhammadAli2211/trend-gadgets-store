import json
import unittest
from unittest.mock import patch

import app


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class CatalogFetchTests(unittest.TestCase):
    @patch.object(app.urllib.request, "urlopen")
    def test_fetch_store_products_reads_all_pages(self, mocked_urlopen):
        mocked_urlopen.side_effect = [
            FakeResponse({
                "success": True,
                "products": [{"_id": "a1", "name": "Product A"}],
                "hasMore": True,
            }),
            FakeResponse({
                "success": True,
                "products": [{"_id": "b2", "name": "Product B"}],
                "hasMore": False,
            }),
        ]

        products = app.fetch_store_products()

        self.assertEqual([item["_id"] for item in products], ["a1", "b2"])
        self.assertEqual(mocked_urlopen.call_count, 2)
        first_url = mocked_urlopen.call_args_list[0].args[0].full_url
        second_url = mocked_urlopen.call_args_list[1].args[0].full_url
        self.assertIn("offset=0", first_url)
        self.assertIn("offset=1", second_url)


if __name__ == "__main__":
    unittest.main()
