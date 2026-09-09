"""Orphan handling: delisting is a timestamp now, not a stamped Status (ADR 0008)."""

import unittest
from datetime import datetime, timezone

from etl.transform.decision_mapping import (
    ORPHAN_RAW_DECISION,
    leftover_status_is_readable,
    orphan_patch_for_row,
)

WHEN = datetime(2026, 9, 9, tzinfo=timezone.utc)


class OrphanStatusTests(unittest.TestCase):
    def test_overwrites_leftover_rostning_pagar_by_delisting_it(self):
        patch = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": "Röstning pågår"},
            now=WHEN,
        )
        self.assertEqual(patch, {"delisted_at": WHEN})

    def test_keeps_leftover_avslutat_status_by_not_delisting_at_all(self):
        """ADR 0002's other branch: the row is not marked delisted, so the view
        keeps resolving its mapped Status."""
        patch = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": "Beslut fattat"},
            now=WHEN,
        )
        self.assertEqual(patch, {})

    def test_never_writes_progress_num_or_a_status(self):
        patch = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": None},
            now=WHEN,
        )
        self.assertEqual(patch, {"delisted_at": WHEN})

    def test_no_longer_stamps_the_sentinel_into_source_owned_raw_decision(self):
        """ADR 0002's sentinel existed because there was nowhere else to record
        the determination. There is now, and `raw_decision` mirrors what the
        Kommun published (ADR 0008) — which never includes this label."""
        patch = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": None},
            now=WHEN,
        )
        self.assertNotIn("raw_decision", patch)
        self.assertNotIn(ORPHAN_RAW_DECISION, patch.values())

    def test_orphan_patch_keeps_existing_raw_decision(self):
        patch = orphan_patch_for_row(
            {"raw_decision": "Beslutad", "standardized_decision": "Beslut fattat"},
            now=WHEN,
        )
        self.assertEqual(patch, {})

    def test_stamps_now_when_no_clock_is_supplied(self):
        patch = orphan_patch_for_row({"raw_decision": None, "standardized_decision": None})
        self.assertIsInstance(patch["delisted_at"], datetime)
        self.assertIsNotNone(patch["delisted_at"].tzinfo)

    def test_a_second_reconcile_does_not_re_delist(self):
        """Idempotent: the first pass makes the row read as Ej längre listad,
        which is a leftover Avslutat Status, so the second pass leaves it be."""
        first = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": None}, now=WHEN
        )
        self.assertIn("delisted_at", first)
        second = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": ORPHAN_RAW_DECISION},
            now=WHEN,
        )
        self.assertEqual(second, {})


class LeftoverStatusIsReadable(unittest.TestCase):
    """The distinction ADR 0009 draws between "no Status" and "unknown Status".

    `api/lib/adminSync.js` asks the same question by joining `proposals_public`
    and reading `visitor_visible`; `tests/etl/load/test_status_matches_the_view`
    pins the two together against the real view.
    """

    def test_a_silent_kommun_is_readable(self):
        self.assertTrue(
            leftover_status_is_readable(
                {"raw_decision": None, "standardized_decision": None}
            )
        )

    def test_a_mapped_label_is_readable(self):
        self.assertTrue(
            leftover_status_is_readable(
                {"raw_decision": "Bifallen", "standardized_decision": "Genomförs"}
            )
        )

    def test_an_unmapped_label_is_not_readable(self):
        self.assertFalse(
            leftover_status_is_readable(
                {"raw_decision": "Arkiverad - Bereds ej", "standardized_decision": None}
            )
        )

    def test_an_empty_label_is_a_label_the_view_cannot_map(self):
        """`proposals_public` gates ADR 0011 on `raw_decision IS NULL`, so an
        empty string is a label like any other — and 52 Förslag emit one."""
        self.assertFalse(
            leftover_status_is_readable(
                {"raw_decision": "", "standardized_decision": None}
            )
        )

    def test_an_unmapped_label_is_never_delisted(self):
        """Getting this wrong hides a Förslag an operator could have rescued by
        mapping the label: `delisted_at` outranks the mapping for good."""
        patch = orphan_patch_for_row(
            {"raw_decision": "Arkiverad - Bereds ej", "standardized_decision": None},
            now=WHEN,
        )
        self.assertEqual(patch, {})


if __name__ == "__main__":
    unittest.main()
