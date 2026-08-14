"""Reconcile seam: left-active Förslag leave Aktivt after sync (#29)."""

import unittest

from etl.load.reconcile import plan_reconcile

ORPHAN_FALLBACK = {
    "standardized_decision": "Ej längre listad",
    "progress_num": None,
}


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
        self.assertEqual(
            plan.orphan_patches_by_matter_id["orphan"],
            {
                "standardized_decision": "Ej längre listad",
                "raw_decision": "Ej längre listad",
            },
        )

    def test_orphan_overwrites_leftover_rostning_pagar(self):
        plan = plan_reconcile(
            existing_rows=[
                {
                    "matter_id": "orphan",
                    "voting_active": True,
                    "standardized_decision": "Röstning pågår",
                    "progress_num": 2,
                }
            ],
            active_matter_ids=set(),
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )
        self.assertEqual(
            plan.orphan_patches_by_matter_id["orphan"],
            {
                "raw_decision": "Ej längre listad",
                "standardized_decision": "Ej längre listad",
            },
        )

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
