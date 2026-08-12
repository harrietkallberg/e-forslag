"""Orphan status resolution via decision_mappings."""

import unittest

from etl.transform.decision_mapping import (
    ORPHAN_RAW_DECISION,
    has_leftover_status,
    orphan_fallback_from_context,
    orphan_patch_for_row,
)


ORPHAN_FALLBACK = {
    "standardized_decision": "Ej längre listad",
    "progress_num": None,
}


class OrphanStatusTests(unittest.TestCase):
    def test_orphan_fallback_uses_decision_mappings(self):
        context = {
            "mappings": {
                ORPHAN_RAW_DECISION: {
                    "standardized_decision": "Ej längre listad",
                    "progress_num": None,
                }
            }
        }
        self.assertEqual(
            orphan_fallback_from_context(context),
            ORPHAN_FALLBACK,
        )

    def test_has_leftover_status_when_either_field_set(self):
        self.assertTrue(has_leftover_status({"standardized_decision": "Avslag"}))
        self.assertTrue(has_leftover_status({"progress_num": 2}))
        self.assertFalse(has_leftover_status({}))

    def test_orphan_patch_preserves_leftover_status(self):
        patch = orphan_patch_for_row(
            {
                "raw_decision": None,
                "standardized_decision": "Röstning pågår",
                "progress_num": 2,
            },
            ORPHAN_FALLBACK,
        )
        self.assertEqual(patch, {"raw_decision": ORPHAN_RAW_DECISION})

    def test_orphan_patch_applies_fallback_when_no_leftover(self):
        patch = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": None, "progress_num": None},
            ORPHAN_FALLBACK,
        )
        self.assertEqual(
            patch,
            {
                "raw_decision": ORPHAN_RAW_DECISION,
                "standardized_decision": "Ej längre listad",
                "progress_num": None,
            },
        )

    def test_orphan_patch_keeps_existing_raw_decision(self):
        patch = orphan_patch_for_row(
            {"raw_decision": "Beslutad", "standardized_decision": None, "progress_num": None},
            ORPHAN_FALLBACK,
        )
        self.assertEqual(
            patch,
            {"standardized_decision": "Ej längre listad", "progress_num": None},
        )


if __name__ == "__main__":
    unittest.main()
