"""Legacy fetch2 must not remain a silent upsert path that skips reconcile (#32)."""

import unittest

import fetch2


class Fetch2RetiredTests(unittest.TestCase):
    def test_main_fails_loudly_pointing_at_supported_sync(self):
        with self.assertRaises(SystemExit) as ctx:
            fetch2.main()
        message = str(ctx.exception)
        self.assertIn("sync_to_api.py", message)
        # SystemExit(str) uses the message as .code; treat any truthy code as failure.
        self.assertTrue(ctx.exception.code)


if __name__ == "__main__":
    unittest.main()
