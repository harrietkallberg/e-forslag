"""Reconcile seam: left-active Förslag leave Aktivt after sync (#29)."""

import unittest

from etl.load.reconcile import plan_reconcile

ORPHAN_FALLBACK = {"standardized_decision": "Ej längre listad"}


class PlanReconcileTests(unittest.TestCase):
    def test_not_in_active_set_is_planned_for_deactivate(self):
        plan = plan_reconcile(
            existing_rows=[
                {
                    "matter_id": "left-active",
                    "voting_active": True,
                    "rostlank": "https://sjalvservice.example.se/forslag/show/left-active",
                    "base_url": "https://sjalvservice.example.se/forslag/",
                }
            ],
            active_matter_ids=set(),
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )
        self.assertIn("left-active", plan.deactivate_matter_ids)

    def test_still_in_active_set_is_not_planned_for_deactivate(self):
        plan = plan_reconcile(
            existing_rows=[
                {
                    "matter_id": "still-active",
                    "voting_active": True,
                    "rostlank": "https://sjalvservice.example.se/forslag/show/still-active",
                    "base_url": "https://sjalvservice.example.se/forslag/",
                }
            ],
            active_matter_ids={"still-active"},
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )
        self.assertNotIn("still-active", plan.deactivate_matter_ids)

    def test_orphan_gets_status_stamp_when_allowed(self):
        plan = plan_reconcile(
            existing_rows=[
                {
                    "matter_id": "orphan",
                    "voting_active": True,
                    "rostlank": "https://sjalvservice.example.se/forslag/show/orphan",
                    "base_url": "https://sjalvservice.example.se/forslag/",
                }
            ],
            active_matter_ids=set(),
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )
        self.assertIn("orphan", plan.orphan_stamp_matter_ids)
        patch = plan.orphan_patches_by_matter_id["orphan"]
        self.assertEqual(patch["raw_decision"], "Ej längre listad")
        self.assertIsNotNone(patch["delisted_at"])

    def test_orphan_overwrites_leftover_rostning_pagar(self):
        plan = plan_reconcile(
            existing_rows=[
                {
                    "matter_id": "orphan",
                    "voting_active": True,
                    "standardized_decision": "Röstning pågår",
                }
            ],
            active_matter_ids=set(),
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )
        patch = plan.orphan_patches_by_matter_id["orphan"]
        self.assertEqual(patch["raw_decision"], "Ej längre listad")
        self.assertIsNotNone(patch["delisted_at"])

    def test_orphan_stamp_skipped_when_not_allowed(self):
        plan = plan_reconcile(
            existing_rows=[
                {
                    "matter_id": "orphan",
                    "voting_active": True,
                    "rostlank": None,
                    "base_url": "https://sjalvservice.example.se/forslag/",
                }
            ],
            active_matter_ids=set(),
            archived_matter_ids=set(),
            orphan_stamp_allowed=False,
            orphan_fallback=ORPHAN_FALLBACK,
        )
        self.assertIn("orphan", plan.deactivate_matter_ids)
        self.assertNotIn("orphan", plan.orphan_stamp_matter_ids)

    def test_archived_hit_is_deactivated_but_not_orphan_stamped(self):
        plan = plan_reconcile(
            existing_rows=[
                {
                    "matter_id": "archived-hit",
                    "voting_active": True,
                    "rostlank": "https://sjalvservice.example.se/forslag/show/archived-hit",
                    "base_url": "https://sjalvservice.example.se/forslag/",
                }
            ],
            active_matter_ids=set(),
            archived_matter_ids={"archived-hit"},
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )
        self.assertIn("archived-hit", plan.deactivate_matter_ids)
        self.assertNotIn("archived-hit", plan.orphan_stamp_matter_ids)

    def test_payload_hit_is_not_orphan_stamped(self):
        plan = plan_reconcile(
            existing_rows=[
                {
                    "matter_id": "payload-hit",
                    "voting_active": True,
                }
            ],
            active_matter_ids=set(),
            archived_matter_ids=set(),
            payload_matter_ids={"payload-hit"},
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )
        self.assertNotIn("payload-hit", plan.orphan_stamp_matter_ids)

    def test_null_rostlank_backfilled_from_base_url(self):
        plan = plan_reconcile(
            existing_rows=[
                {
                    "matter_id": "needs-link",
                    "voting_active": True,
                    "rostlank": None,
                    "base_url": "https://sjalvservice.example.se/forslag/",
                }
            ],
            active_matter_ids=set(),
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )
        self.assertEqual(
            plan.rostlank_by_matter_id["needs-link"],
            "https://sjalvservice.example.se/forslag/show/needs-link",
        )

    def test_a_delisted_forslag_back_in_the_active_feed_is_relisted(self):
        """Under the old shape the next upsert overwrote the Status sentinel;
        delisting is a timestamp now, so something has to clear it."""
        plan = plan_reconcile(
            existing_rows=[
                {
                    "matter_id": "returned",
                    "voting_active": False,
                    "delisted_at": "2026-01-01T00:00:00+00:00",
                }
            ],
            active_matter_ids={"returned"},
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )
        self.assertIn("returned", plan.relist_matter_ids)

    def test_a_delisted_forslag_back_in_the_archived_feed_is_relisted(self):
        plan = plan_reconcile(
            existing_rows=[
                {
                    "matter_id": "returned",
                    "voting_active": False,
                    "delisted_at": "2026-01-01T00:00:00+00:00",
                }
            ],
            active_matter_ids=set(),
            archived_matter_ids={"returned"},
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )
        self.assertIn("returned", plan.relist_matter_ids)

    def test_a_forslag_that_was_never_delisted_is_not_relisted(self):
        plan = plan_reconcile(
            existing_rows=[{"matter_id": "ordinary", "voting_active": True}],
            active_matter_ids={"ordinary"},
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )
        self.assertEqual(plan.relist_matter_ids, frozenset())

    def test_a_delisted_forslag_still_absent_stays_delisted(self):
        plan = plan_reconcile(
            existing_rows=[
                {
                    "matter_id": "gone",
                    "voting_active": False,
                    "delisted_at": "2026-01-01T00:00:00+00:00",
                }
            ],
            active_matter_ids=set(),
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )
        self.assertEqual(plan.relist_matter_ids, frozenset())

    def test_rostlank_not_invented_without_base_url_or_when_already_set(self):
        plan = plan_reconcile(
            existing_rows=[
                {
                    "matter_id": "no-base",
                    "voting_active": True,
                    "rostlank": None,
                    "base_url": None,
                },
                {
                    "matter_id": "has-link",
                    "voting_active": True,
                    "rostlank": "https://sjalvservice.example.se/forslag/show/has-link",
                    "base_url": "https://sjalvservice.example.se/forslag/",
                },
            ],
            active_matter_ids=set(),
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )
        self.assertNotIn("no-base", plan.rostlank_by_matter_id)
        self.assertNotIn("has-link", plan.rostlank_by_matter_id)


if __name__ == "__main__":
    unittest.main()
