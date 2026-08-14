"""Orphan status resolution via decision_mappings."""

import unittest

from etl.transform.decision_mapping import (
    ORPHAN_RAW_DECISION,
    orphan_fallback_from_context,
    orphan_patch_for_row,
)


ORPHAN_FALLBACK = {
    "standardized_decision": "Ej längre listad",
    "progress_num": 4,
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
            {
                "standardized_decision": "Ej längre listad",
                "progress_num": None,
            },
        )

    def test_overwrites_leftover_rostning_pagar(self):
        patch = orphan_patch_for_row(
            {
                "raw_decision": None,
                "standardized_decision": "Röstning pågår",
                "progress_num": 2,
            },
            ORPHAN_FALLBACK,
        )
        self.assertEqual(patch["standardized_decision"], "Ej längre listad")
        self.assertEqual(patch["raw_decision"], ORPHAN_RAW_DECISION)
        self.assertNotIn("progress_num", patch)

    def test_keeps_leftover_avslutat_status(self):
        patch = orphan_patch_for_row(
            {
                "raw_decision": None,
                "standardized_decision": "Beslut fattat",
                "progress_num": 4,
            },
            ORPHAN_FALLBACK,
        )
        self.assertEqual(patch, {"raw_decision": ORPHAN_RAW_DECISION})

    def test_never_writes_progress_num(self):
        patch = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": None, "progress_num": None},
            ORPHAN_FALLBACK,
        )
        self.assertEqual(patch["standardized_decision"], "Ej längre listad")
        self.assertNotIn("progress_num", patch)

    def test_leftover_is_status_not_progress_num(self):
        patch = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": None, "progress_num": 2},
            ORPHAN_FALLBACK,
        )
        self.assertEqual(patch["standardized_decision"], "Ej längre listad")
        self.assertNotIn("progress_num", patch)

    def test_orphan_patch_keeps_existing_raw_decision(self):
        patch = orphan_patch_for_row(
            {
                "raw_decision": "Beslutad",
                "standardized_decision": None,
                "progress_num": None,
            },
            ORPHAN_FALLBACK,
        )
        self.assertEqual(patch, {"standardized_decision": "Ej längre listad"})

    def test_sets_status_to_ej_langre_listad_even_when_fallback_differs(self):
        patch = orphan_patch_for_row(
            {"raw_decision": None, "standardized_decision": None},
            {"standardized_decision": "Genomförs ej"},
        )
        self.assertEqual(patch["standardized_decision"], "Ej längre listad")


if __name__ == "__main__":
    unittest.main()
