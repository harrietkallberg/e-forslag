"""A failed or skipped Göteborg detail page must not cost it its Sammanfattning.

`prepare_proposal_for_sync` withholds the detail-owned columns when a detail
page could not be read, so the sync never invents text it does not have. For
the standard provider those columns are description, summary and files —
all three come off `show/{matter_id}`.

Göteborg's do not. Its `Sammanfattning` arrives on the statistics API in the
same call as `Rubrik`, so it is list data: fresh on every run, and available
precisely when the detail page is not. Treating it as detail-owned would throw
away a value already in hand over an unrelated failure, and — worse, because it
is silent — would pin the *stored* summary over the fresh one on every skip,
so a Sammanfattning the Kommun edited would never land again.

Before ADR 0016 this could not happen: Göteborg had no detail fetch, so every
row took the "fetched" path. Wiring one in is what put these paths under it.
"""

from __future__ import annotations

import unittest

from jobs.sync_proposals import (
    DETAIL_OWNED_COLUMNS,
    GOTEBORG_DETAIL_OWNED_COLUMNS,
    prepare_proposal_for_sync,
)

FRESH_SUMMARY = "Sammanfattning från statistik-API:t"
STORED_SUMMARY = "En äldre sammanfattning"


def _goteborg_row():
    """A normalized Göteborg row: summary present, description not yet fetched."""
    return {
        "municipality_safe_name": "goteborg-1480",
        "matter_id": "13218",
        "title": "Förbud för budmopeder",
        "summary": FRESH_SUMMARY,
        "concerns": "Trafik och kommunikationer",
        "standardized_decision": "Beslut fattat",
        "files": [],
    }


def _stored():
    return {
        "content_hash": "abc",
        "description": "Redan hämtad brödtext",
        "summary": STORED_SUMMARY,
        "files": [],
    }


class GoteborgKeepsItsListSuppliedSummary(unittest.TestCase):
    def test_a_skipped_detail_page_keeps_the_fresh_summary(self):
        prepared = prepare_proposal_for_sync(
            _goteborg_row(),
            existing=_stored(),
            detail_fetch_succeeded=False,
            detail_fetch_skipped=True,
            storage=None,
            in_active_feed=False,
            mirror_concerns=True,
            detail_owned_columns=GOTEBORG_DETAIL_OWNED_COLUMNS,
        )
        self.assertEqual(prepared["summary"], FRESH_SUMMARY)
        # The body is still the stored one — that column *is* detail-owned.
        self.assertEqual(prepared["description"], "Redan hämtad brödtext")

    def test_an_unavailable_detail_page_keeps_the_fresh_summary(self):
        prepared = prepare_proposal_for_sync(
            _goteborg_row(),
            existing=_stored(),
            detail_fetch_succeeded=False,
            detail_fetch_skipped=False,
            storage=None,
            in_active_feed=False,
            mirror_concerns=True,
            detail_owned_columns=GOTEBORG_DETAIL_OWNED_COLUMNS,
        )
        self.assertEqual(prepared["summary"], FRESH_SUMMARY)
        self.assertEqual(prepared["description"], "Redan hämtad brödtext")

    def test_a_first_ever_fetch_that_fails_withholds_only_the_body(self):
        prepared = prepare_proposal_for_sync(
            _goteborg_row(),
            existing=None,
            detail_fetch_succeeded=False,
            detail_fetch_skipped=False,
            storage=None,
            in_active_feed=False,
            mirror_concerns=True,
            detail_owned_columns=GOTEBORG_DETAIL_OWNED_COLUMNS,
        )
        self.assertNotIn("description", prepared)
        self.assertEqual(prepared["summary"], FRESH_SUMMARY)


class TheStandardProviderIsUnchanged(unittest.TestCase):
    """The default set still covers all three, since one page supplies them."""

    def test_summary_is_still_detail_owned_by_default(self):
        self.assertEqual(DETAIL_OWNED_COLUMNS, ("description", "summary", "files"))

        row = {
            "municipality_safe_name": "falun-2080",
            "matter_id": "77",
            "title": "Ett förslag",
            "summary": "skulle skrivits över",
            "standardized_decision": "Beslut fattat",
            "files": [],
        }
        prepared = prepare_proposal_for_sync(
            row,
            existing=_stored(),
            detail_fetch_succeeded=False,
            detail_fetch_skipped=True,
            storage=None,
            in_active_feed=False,
        )
        self.assertEqual(prepared["summary"], STORED_SUMMARY)


if __name__ == "__main__":
    unittest.main()
