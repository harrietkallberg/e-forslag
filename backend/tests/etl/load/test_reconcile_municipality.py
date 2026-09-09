"""Direct-path reconcile seam: leftovers leave Aktivt after upsert (#30)."""

import unittest
from datetime import datetime, timezone

from etl.load.proposals_store import MemoryProposalsStore
from etl.load.reconcile import reconcile_municipality, sync_municipality_direct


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
        # Delisted by timestamp; the Kommun's own `raw_decision` (here, none)
        # is left exactly as published (ADR 0008).
        self.assertEqual(left["standardized_decision"], "Ej längre listad")
        self.assertIsNone(left.get("raw_decision"))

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
            base_url="https://sjalvservice.example.se/forslag/",
        )

        orphan = store.get("ljusdal-2161", "orphan")
        self.assertFalse(orphan["voting_active"])
        self.assertEqual(orphan["standardized_decision"], "Ej längre listad")
        self.assertIsNone(orphan.get("raw_decision"))
        self.assertIsNotNone(orphan["delisted_at"])
        self.assertNotIn("progress_num", orphan)

    def test_orphan_overwrites_leftover_rostning_pagar(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "matter_id": "orphan",
                    "voting_active": True,
                }
            ]
        )

        reconcile_municipality(
            store,
            municipality_safe_name="ljusdal-2161",
            active_matter_ids=set(),
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
        )

        orphan = store.get("ljusdal-2161", "orphan")
        self.assertEqual(orphan["standardized_decision"], "Ej längre listad")
        self.assertIsNotNone(orphan["delisted_at"])
        self.assertIsNone(orphan.get("raw_decision"))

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
            base_url="https://sjalvservice.example.se/forslag/",
        )

        row = store.get("ljusdal-2161", "archived-hit")
        self.assertFalse(row["voting_active"])
        self.assertEqual(row["raw_decision"], "Beslutad")
        self.assertIsNone(row.get("delisted_at"))
        self.assertNotEqual(row.get("standardized_decision"), "Ej längre listad")


class DelistingIsAMaintainedDetermination(unittest.TestCase):
    """The four rules the phase-2 spec singles out, on the write side.

    The read side is pinned by `tests/migration/test_proposals_public_view.py`;
    these are their mirrors. Rule 2 wrong hides Förslag that should be visible,
    rule 3 wrong hides them forever, and neither failure is visible from the
    view alone.
    """

    WHEN = datetime(2026, 9, 9, 12, 0, tzinfo=timezone.utc)

    def store(self, *rows):
        return MemoryProposalsStore(
            [{"municipality_safe_name": "ljusdal-2161", **row} for row in rows]
        )

    def reconcile(self, store, **kwargs):
        kwargs.setdefault("active_matter_ids", set())
        kwargs.setdefault("archived_matter_ids", set())
        kwargs.setdefault("orphan_stamp_allowed", True)
        return reconcile_municipality(
            store, municipality_safe_name="ljusdal-2161", now=self.WHEN, **kwargs
        )

    # Rule 1 — set delisted_at on an empty or Röstning pågår leftover.

    def test_rule_1_delists_a_forslag_absent_from_both_feeds(self):
        store = self.store({"matter_id": "gone", "voting_active": True})
        self.reconcile(store)
        self.assertEqual(store.get("ljusdal-2161", "gone")["delisted_at"], self.WHEN)

    # Rule 2 — decline when some other Avslutat Status is already there.

    def test_rule_2_declines_when_a_leftover_avslutat_status_is_already_there(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "matter_id": "decided",
                    "voting_active": False,
                    "raw_decision": "Bifallen",
                }
            ],
            decision_mappings=[
                {
                    "municipality_safe_name": "ljusdal-2161",
                    "raw_decision": "Bifallen",
                    "standardized_decision": "Beslut fattat",
                }
            ],
        )
        self.reconcile(store)
        row = store.get("ljusdal-2161", "decided")
        self.assertIsNone(row.get("delisted_at"))
        self.assertEqual(row["standardized_decision"], "Beslut fattat")

    def test_rule_2_also_declines_when_the_status_cannot_be_read_at_all(self):
        """An unmapped label is not "no Status", it is "unknown Status", and
        delisting on the strength of it would outlive the mapping that would
        have explained it."""
        store = self.store(
            {"matter_id": "unmapped", "voting_active": True, "raw_decision": "Aldrig mappad"}
        )
        self.reconcile(store)
        row = store.get("ljusdal-2161", "unmapped")
        self.assertIsNone(row.get("delisted_at"))
        # Everything that needs no Status still happens.
        self.assertFalse(row["voting_active"])

    # Rule 3 — clear it when the Förslag reappears.

    def test_rule_3_clears_delisted_at_on_return_to_either_feed(self):
        for feed in ("active_matter_ids", "archived_matter_ids"):
            with self.subTest(feed=feed):
                store = self.store(
                    {"matter_id": "returned", "voting_active": False, "delisted_at": self.WHEN}
                )
                self.reconcile(store, **{feed: {"returned"}})
                self.assertIsNone(store.get("ljusdal-2161", "returned")["delisted_at"])

    def test_rule_3_does_not_clear_on_a_failed_archived_fetch(self):
        """orphan_stamp_allowed=False is a softened archived failure: nothing is
        known, so nothing is concluded in either direction."""
        store = self.store(
            {"matter_id": "unknown", "voting_active": False, "delisted_at": self.WHEN}
        )
        self.reconcile(store, orphan_stamp_allowed=False)
        self.assertEqual(store.get("ljusdal-2161", "unknown")["delisted_at"], self.WHEN)

    # Rule 4 — populate last_seen_in_active_feed_at.

    def test_rule_4_stamps_last_seen_for_every_forslag_in_the_active_feed(self):
        store = self.store(
            {"matter_id": "listed", "voting_active": True},
            {"matter_id": "gone", "voting_active": True},
        )
        self.reconcile(store, active_matter_ids={"listed"})

        listed = store.get("ljusdal-2161", "listed")
        gone = store.get("ljusdal-2161", "gone")
        self.assertEqual(listed["last_seen_in_active_feed_at"], self.WHEN)
        # Absence is not an observation: the Förslag that left keeps whatever
        # its last real sighting was, which here is none at all.
        self.assertIsNone(gone.get("last_seen_in_active_feed_at"))

    def test_rule_4_shares_one_timestamp_with_the_delisting_it_justifies(self):
        store = self.store(
            {"matter_id": "listed", "voting_active": True},
            {"matter_id": "gone", "voting_active": True},
        )
        self.reconcile(store, active_matter_ids={"listed"})
        self.assertEqual(
            store.get("ljusdal-2161", "listed")["last_seen_in_active_feed_at"],
            store.get("ljusdal-2161", "gone")["delisted_at"],
        )

    def test_an_archived_only_forslag_does_not_get_a_last_seen_stamp(self):
        store = self.store({"matter_id": "archived", "voting_active": False})
        self.reconcile(store, archived_matter_ids={"archived"})
        row = store.get("ljusdal-2161", "archived")
        self.assertIsNone(row.get("last_seen_in_active_feed_at"))
        self.assertIsNone(row.get("delisted_at"))


if __name__ == "__main__":
    unittest.main()
