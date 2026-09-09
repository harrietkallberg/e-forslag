"""CI write-mode selection + admin-sync API payload contract (#31)."""

import unittest

from jobs.sync_proposals import WriteTarget, admin_sync_payload, resolve_write_mode


class ResolveWriteModeTests(unittest.TestCase):
    def test_uses_api_when_both_secrets_set(self):
        self.assertEqual(
            resolve_write_mode("https://api.example/api/admin-sync", "secret"),
            "api",
        )

    def test_falls_back_to_direct_when_api_secrets_missing(self):
        # Matches GitHub Actions today: DATABASE_URL set, API_SYNC_* empty
        self.assertEqual(resolve_write_mode("", ""), "direct")
        self.assertEqual(resolve_write_mode(None, None), "direct")
        self.assertEqual(resolve_write_mode("https://api.example/sync", ""), "direct")
        self.assertEqual(resolve_write_mode("", "token-only"), "direct")


class WriteTargetTests(unittest.TestCase):
    """The three write settings travel as one object because they are one
    decision: `mode` is derived from the other two, and a half-configured pair
    must never reach `post_rows` as credentials."""

    def test_both_secrets_present_gives_an_http_target_carrying_them(self):
        target = WriteTarget.resolve("https://api.example/api/admin-sync ", " secret")

        self.assertTrue(target.writes_over_http)
        self.assertEqual(target.api_sync_url, "https://api.example/api/admin-sync")
        self.assertEqual(target.sync_token, "secret")

    def test_a_half_configured_pair_writes_direct_and_says_so(self):
        for url, token in (("https://api.example/sync", ""), ("", "token-only")):
            with self.subTest(url=url, token=token):
                target = WriteTarget.resolve(url, token)
                self.assertFalse(target.writes_over_http)
                self.assertEqual(target.mode, "direct")

    def test_nothing_configured_is_the_ci_case(self):
        target = WriteTarget.resolve(None, None)

        self.assertEqual(target, WriteTarget("direct", "", ""))


class AdminSyncPayloadTests(unittest.TestCase):
    def test_api_payload_includes_explicit_active_ids_and_orphan_flag(self):
        body = admin_sync_payload(
            municipality_safe_name="ljusdal-2161",
            rows=[{"matter_id": "a", "voting_active": True}],
            active_matter_ids={"a"},
            archived_matter_ids={"b"},
            orphan_stamp_allowed=False,
            base_url="https://sjalvservice.example.se/forslag/",
        )
        self.assertEqual(body["municipality_safe_name"], "ljusdal-2161")
        self.assertEqual(body["rows"], [{"matter_id": "a", "voting_active": True}])
        self.assertEqual(body["active_matter_ids"], ["a"])
        self.assertEqual(body["archived_matter_ids"], ["b"])
        self.assertIs(body["orphan_stamp_allowed"], False)
        self.assertNotIn("orphan_fallback", body)
        self.assertEqual(body["base_url"], "https://sjalvservice.example.se/forslag/")

    def test_api_payload_sends_empty_rows_so_reconcile_still_runs(self):
        body = admin_sync_payload(
            municipality_safe_name="ljusdal-2161",
            rows=[],
            active_matter_ids=set(),
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            base_url=None,
        )
        self.assertEqual(body["rows"], [])
        self.assertEqual(body["active_matter_ids"], [])
        self.assertEqual(body["archived_matter_ids"], [])
        self.assertIs(body["orphan_stamp_allowed"], True)
        self.assertNotIn("orphan_fallback", body)
        self.assertNotIn("base_url", body)

    def test_api_payload_lets_a_matter_be_archived_without_a_row_this_run(self):
        body = admin_sync_payload(
            municipality_safe_name="ljusdal-2161",
            rows=[],
            active_matter_ids=set(),
            archived_matter_ids={"c", "a", "b"},
            orphan_stamp_allowed=True,
        )
        self.assertEqual(body["archived_matter_ids"], ["a", "b", "c"])


if __name__ == "__main__":
    unittest.main()
