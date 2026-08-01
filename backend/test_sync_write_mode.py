"""Regression: CI sync must not require API_SYNC_URL when Supabase creds exist."""

import unittest

from sync_to_api import resolve_write_mode


class ResolveWriteModeTests(unittest.TestCase):
    def test_uses_api_when_both_secrets_set(self):
        self.assertEqual(
            resolve_write_mode("https://api.example/api/admin-sync", "secret"),
            "api",
        )

    def test_falls_back_to_direct_when_api_secrets_missing(self):
        # Matches GitHub Actions today: SUPABASE_* set, API_SYNC_* empty
        self.assertEqual(resolve_write_mode("", ""), "direct")
        self.assertEqual(resolve_write_mode(None, None), "direct")
        self.assertEqual(resolve_write_mode("https://api.example/sync", ""), "direct")
        self.assertEqual(resolve_write_mode("", "token-only"), "direct")


if __name__ == "__main__":
    unittest.main()
