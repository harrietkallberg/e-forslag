"""Direct-path reconcile seam: leftovers leave Aktivt after upsert (#30)."""

import unittest

from etl.load.proposals_store import MemoryProposalsStore
from etl.load.reconcile import reconcile_municipality, sync_municipality_direct

ORPHAN_FALLBACK = {"standardized_decision": "Ej längre listad"}


class ReconcileMunicipalityTests(unittest.TestCase):
    def test_not_in_active_set_leaves_aktivt(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "matter_id": "left-active",
                    "voting_active": True,
                    "rostlank": "https://sjalvservice.example.se/forslag/show/left-active",
                },
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "matter_id": "still-active",
                    "voting_active": True,
                    "rostlank": "https://sjalvservice.example.se/forslag/show/still-active",
                },
            ]
        )

        reconcile_municipality(
            store,
            municipality_safe_name="ljusdal-2161",
            active_matter_ids={"still-active"},
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
            base_url="https://sjalvservice.example.se/forslag/",
        )

        left = store.get("ljusdal-2161", "left-active")
        still = store.get("ljusdal-2161", "still-active")
        self.assertFalse(left["voting_active"])
        self.assertTrue(still["voting_active"])

    def test_direct_sync_upserts_then_reconciles_leftovers(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "matter_id": "left-active",
                    "voting_active": True,
                    "rostlank": None,
                }
            ]
        )

        sync_municipality_direct(
            store,
            municipality_safe_name="ljusdal-2161",
            rows=[
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "matter_id": "still-active",
                    "voting_active": True,
                    "rostlank": "https://sjalvservice.example.se/forslag/show/still-active",
                }
            ],
            active_matter_ids={"still-active"},
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
            base_url="https://sjalvservice.example.se/forslag/",
        )

        left = store.get("ljusdal-2161", "left-active")
        still = store.get("ljusdal-2161", "still-active")
        self.assertIsNotNone(still)
        self.assertTrue(still["voting_active"])
        self.assertFalse(left["voting_active"])
        self.assertEqual(
            left["rostlank"],
            "https://sjalvservice.example.se/forslag/show/left-active",
        )
        self.assertEqual(left["raw_decision"], "Ej längre listad")

    def test_orphan_stamp_applied_when_allowed(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "matter_id": "orphan",
                    "voting_active": True,
                    "rostlank": "https://sjalvservice.example.se/forslag/show/orphan",
                }
            ]
        )

        reconcile_municipality(
            store,
            municipality_safe_name="ljusdal-2161",
            active_matter_ids=set(),
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
            base_url="https://sjalvservice.example.se/forslag/",
        )

        orphan = store.get("ljusdal-2161", "orphan")
        self.assertFalse(orphan["voting_active"])
        self.assertEqual(orphan["standardized_decision"], "Ej längre listad")
        self.assertEqual(orphan["raw_decision"], "Ej längre listad")
        self.assertIsNotNone(orphan["delisted_at"])
        self.assertNotIn("progress_num", orphan)

    def test_orphan_overwrites_leftover_rostning_pagar(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "matter_id": "orphan",
                    "voting_active": True,
                    "standardized_decision": "Röstning pågår",
                }
            ]
        )

        reconcile_municipality(
            store,
            municipality_safe_name="ljusdal-2161",
            active_matter_ids=set(),
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )

        orphan = store.get("ljusdal-2161", "orphan")
        self.assertEqual(orphan["standardized_decision"], "Ej längre listad")
        self.assertIsNotNone(orphan["delisted_at"])
        self.assertEqual(orphan["raw_decision"], "Ej längre listad")

    def test_orphan_stamp_skipped_when_archived_fetch_failed(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "matter_id": "orphan",
                    "voting_active": True,
                    "rostlank": None,
                    "raw_decision": None,
                }
            ]
        )

        reconcile_municipality(
            store,
            municipality_safe_name="ljusdal-2161",
            active_matter_ids=set(),
            archived_matter_ids=set(),
            orphan_stamp_allowed=False,
            orphan_fallback=ORPHAN_FALLBACK,
            base_url="https://sjalvservice.example.se/forslag/",
        )

        orphan = store.get("ljusdal-2161", "orphan")
        self.assertFalse(orphan["voting_active"])
        self.assertIsNone(orphan.get("raw_decision"))
        self.assertIsNone(orphan.get("delisted_at"))
        self.assertNotEqual(orphan.get("standardized_decision"), "Ej längre listad")

    def test_null_rostlank_backfilled_from_base_url(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "matter_id": "needs-link",
                    "voting_active": True,
                    "rostlank": None,
                }
            ]
        )

        reconcile_municipality(
            store,
            municipality_safe_name="ljusdal-2161",
            active_matter_ids=set(),
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
            base_url="https://sjalvservice.example.se/forslag/",
        )

        row = store.get("ljusdal-2161", "needs-link")
        self.assertEqual(
            row["rostlank"],
            "https://sjalvservice.example.se/forslag/show/needs-link",
        )

    def test_a_delisted_forslag_that_comes_back_becomes_visible_again(self):
        """A relisted Förslag must not stay hidden: proposals_public resolves
        delisted_at ahead of everything else, so reconcile has to clear it."""
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "matter_id": "returned",
                    "voting_active": True,
                    "raw_decision": None,
                    "delisted_at": "2026-01-01T00:00:00+00:00",
                }
            ]
        )

        reconcile_municipality(
            store,
            municipality_safe_name="ljusdal-2161",
            active_matter_ids={"returned"},
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )

        row = store.get("ljusdal-2161", "returned")
        self.assertIsNone(row["delisted_at"])
        self.assertEqual(row["standardized_decision"], "Röstning pågår")

    def test_archived_hit_deactivated_but_not_orphan_stamped(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "matter_id": "archived-hit",
                    "voting_active": True,
                    "rostlank": "https://sjalvservice.example.se/forslag/show/archived-hit",
                    "raw_decision": "Beslutad",
                }
            ]
        )

        reconcile_municipality(
            store,
            municipality_safe_name="ljusdal-2161",
            active_matter_ids=set(),
            archived_matter_ids={"archived-hit"},
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
            base_url="https://sjalvservice.example.se/forslag/",
        )

        row = store.get("ljusdal-2161", "archived-hit")
        self.assertFalse(row["voting_active"])
        self.assertEqual(row["raw_decision"], "Beslutad")
        self.assertIsNone(row.get("delisted_at"))
        self.assertNotEqual(row.get("standardized_decision"), "Ej längre listad")


if __name__ == "__main__":
    unittest.main()
