import unittest

import app


class SocialUrlValidationTests(unittest.TestCase):
    def test_accepts_public_facebook_and_instagram_urls(self):
        self.assertTrue(app.is_allowed_social_url("https://www.facebook.com/groups/example"))
        self.assertTrue(app.is_allowed_social_url("https://instagram.com/example/"))
        self.assertTrue(app.is_allowed_social_url("https://m.facebook.com/example"))

    def test_rejects_http_and_unrelated_domains(self):
        self.assertFalse(app.is_allowed_social_url("http://facebook.com/groups/example"))
        self.assertFalse(app.is_allowed_social_url("https://example.com/facebook.com"))
        self.assertFalse(app.is_allowed_social_url("https://evilfacebook.com/groups/example"))

    def test_rejects_local_addresses_credentials_and_unusual_ports(self):
        self.assertFalse(app.is_allowed_social_url("https://127.0.0.1/admin"))
        self.assertFalse(app.is_allowed_social_url("https://localhost/admin"))
        self.assertFalse(app.is_allowed_social_url("https://user:pass@facebook.com/groups/example"))
        self.assertFalse(app.is_allowed_social_url("https://facebook.com:8443/groups/example"))

    def test_rejects_malformed_urls(self):
        self.assertFalse(app.is_allowed_social_url("not a url"))
        self.assertFalse(app.is_allowed_social_url("https://"))
        self.assertFalse(app.is_allowed_social_url("javascript:alert(1)"))


if __name__ == "__main__":
    unittest.main()
