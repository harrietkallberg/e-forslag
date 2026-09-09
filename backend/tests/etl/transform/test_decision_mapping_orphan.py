"""Orphan handling: delisting is a timestamp now, not a stamped Status (ADR 0008)."""

import unittest
from datetime import datetime, timezone

from etl.transform.decision_mapping import (
    ORPHAN_RAW_DECISION,
    orphan_fallback_from_context,
    orphan_patch_for_row,
)

ORPHAN_FALLBACK = {"standardized_decision": "Ej längre listad"}
WHEN = datetime(2026, 9, 9, tzinfo=timezone.utc)


class OrphanStatusTests(unittest.TestCase):
    def test_orphan_fallback_uses_decision_mappings(self):
        context = {
            "mappings": {
                ORPHAN_RAW_DECISION: {"standardized_decision": "Ej längre listad"}
            }
        }
        self.assertEqual(
            orphan_fallback_from_context(context),
            {"standardized_decision": "Ej längre listad"},
        )

    def test_orphan_fallback_carries_no_progress_num(self):
        context = {"mappings": {}}
        self.assertNotIn("progress_num", orphan_fallback_from_context(context))

    def test_overwrites_leftover_rostning_pagar_by_delisting_it(self):
        patch = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": "Röstning pågår"},
            ORPHAN_FALLBACK,
            now=WHEN,
        )
        self.assertEqual(patch["delisted_at"], WHEN)
        self.assertEqual(patch["raw_decision"], ORPHAN_RAW_DECISION)

    def test_keeps_leftover_avslutat_status_by_not_delisting_at_all(self):
        """ADR 0002's other branch: the row is not marked delisted, so the view
        keeps resolving its mapped Status."""
        patch = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": "Beslut fattat"},
            ORPHAN_FALLBACK,
            now=WHEN,
        )
        self.assertEqual(patch, {"raw_decision": ORPHAN_RAW_DECISION})

    def test_never_writes_progress_num_or_a_status(self):
        patch = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": None},
            ORPHAN_FALLBACK,
            now=WHEN,
        )
        self.assertEqual(
            patch, {"raw_decision": ORPHAN_RAW_DECISION, "delisted_at": WHEN}
        )

    def test_orphan_patch_keeps_existing_raw_decision(self):
        patch = orphan_patch_for_row(
            {"raw_decision": "Beslutad", "standardized_decision": None},
            ORPHAN_FALLBACK,
            now=WHEN,
        )
        self.assertEqual(patch, {"delisted_at": WHEN})

    def test_delists_even_when_the_fallback_says_something_else(self):
        patch = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": None},
            {"standardized_decision": "Genomförs ej"},
            now=WHEN,
        )
        self.assertEqual(patch["delisted_at"], WHEN)

    def test_stamps_now_when_no_clock_is_supplied(self):
        patch = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": None}, ORPHAN_FALLBACK
        )
        self.assertIsInstance(patch["delisted_at"], datetime)
        self.assertIsNotNone(patch["delisted_at"].tzinfo)

    def test_a_second_reconcile_does_not_re_delist(self):
        """Idempotent: the first pass makes the row read as Ej längre listad,
        which is a leftover Avslutat Status, so the second pass leaves it be."""
        first = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": None},
            ORPHAN_FALLBACK,
            now=WHEN,
        )
        self.assertIn("delisted_at", first)
        second = orphan_patch_for_row(
            {"raw_decision": ORPHAN_RAW_DECISION, "standardized_decision": ORPHAN_RAW_DECISION},
            ORPHAN_FALLBACK,
            now=WHEN,
        )
        self.assertEqual(second, {})


if __name__ == "__main__":
    unittest.main()
