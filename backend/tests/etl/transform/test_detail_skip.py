"""The four conditions that let a detail page go unfetched (ADR 0013).

Both directions are pinned deliberately. A test suite that only proved the
skip applies would pass just as happily if the predicate returned False for
everything — which is the version that serves stale text and re-mirrors
nothing. So there is one test for the Förslag that must be skipped, and one
per condition for the Förslag that must not be.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from etl.transform.detail_skip import should_fetch_details


def archived_item(**overrides) -> dict:
    """A row as the archived list feed parses it."""
    item = {
        "proposal_id": "4711",
        "title": "Bygg en cykelbana längs Runn",
        "raw_decision": "Bifallen",
        "end_date": "2025-03-01",
        "votes": 214,
        "voting_active": False,
    }
    item.update(overrides)
    return item


def stored_row(**overrides) -> dict:
    """The same Förslag as `list_amne_sync_state` hands it back.

    `end_date` comes back as an aware datetime, because the column is
    TIMESTAMPTZ — the mismatch with the feed's plain string is exactly what
    the predicate has to reconcile, so the fixture keeps it.
    """
    row = {
        "matter_id": "4711",
        "content_hash": "a" * 64,
        "title": "Bygg en cykelbana längs Runn",
        "raw_decision": "Bifallen",
        "end_date": datetime(2025, 3, 1, tzinfo=timezone.utc),
        "voting_active": False,
    }
    row.update(overrides)
    return row


class AnUnchangedAvslutatForslagIsSkippedTests(unittest.TestCase):
    def test_nothing_the_list_feed_says_has_moved_so_nothing_is_fetched(self):
        self.assertFalse(should_fetch_details(archived_item(), stored_row()))

    def test_a_vote_count_that_moved_is_not_a_reason_to_read_the_detail_page(self):
        """`votes` is upserted from the list feed either way (ADR 0013).

        This is the condition the whole saving rests on: votes move on most of
        the corpus most days, so a predicate that compared them would skip
        almost nothing.
        """
        self.assertFalse(
            should_fetch_details(archived_item(votes=9999), stored_row())
        )

    def test_an_end_date_the_feed_writes_differently_still_compares_equal(self):
        """The feed's string and the column's datetime are the same instant.

        `normalize_for_db` turns `2025-03-01` into `2025-03-01T00:00:00Z` on
        the way in, so the stored value is midnight UTC. A predicate that
        compared the raw forms would find them different every single run and
        skip nothing.
        """
        self.assertFalse(
            should_fetch_details(
                archived_item(end_date="2025-03-01T00:00:00"), stored_row()
            )
        )


class EveryConditionThatForcesAFetchTests(unittest.TestCase):
    def test_1_a_forslag_we_have_never_seen_is_fetched(self):
        self.assertTrue(should_fetch_details(archived_item(), None))
        self.assertTrue(should_fetch_details(archived_item(), {}))

    def test_2_a_forslag_whose_details_were_never_read_is_fetched(self):
        """No `content_hash` means no successful detail fetch has ever landed.

        Without this the very first sync after a Kommun is connected would
        skip its whole archive and leave every description NULL for good.
        """
        self.assertTrue(
            should_fetch_details(archived_item(), stored_row(content_hash=None))
        )

    def test_3_an_aktivt_forslag_is_fetched_however_it_is_aktivt(self):
        """Either side saying Aktivt is enough (ADR 0013 condition 3).

        The stored side matters as much as the incoming one: a Förslag that
        has just closed is `voting_active` in the database and not in the feed,
        and that transition is precisely when its decision and its attachments
        are written.
        """
        self.assertTrue(
            should_fetch_details(archived_item(voting_active=True), stored_row())
        )
        self.assertTrue(
            should_fetch_details(archived_item(), stored_row(voting_active=True))
        )

    def test_4_a_title_the_kommun_edited_is_fetched(self):
        self.assertTrue(
            should_fetch_details(
                archived_item(title="Bygg en cykelbana längs hela Runn"), stored_row()
            )
        )

    def test_4_a_decision_the_kommun_published_is_fetched(self):
        self.assertTrue(
            should_fetch_details(archived_item(raw_decision="Avslagen"), stored_row())
        )

    def test_4_an_end_date_the_kommun_moved_is_fetched(self):
        self.assertTrue(
            should_fetch_details(archived_item(end_date="2025-04-01"), stored_row())
        )

    def test_a_field_appearing_or_disappearing_counts_as_changed(self):
        for field in ("title", "raw_decision", "end_date"):
            with self.subTest(field=field, side="feed"):
                self.assertTrue(
                    should_fetch_details(archived_item(**{field: None}), stored_row())
                )
            with self.subTest(field=field, side="stored"):
                self.assertTrue(
                    should_fetch_details(archived_item(), stored_row(**{field: None}))
                )

    def test_an_end_date_neither_side_can_parse_is_fetched_rather_than_assumed(self):
        """The predicate fails towards fetching, which is the cheap mistake."""
        self.assertTrue(
            should_fetch_details(archived_item(end_date="sometime in March"), stored_row())
        )

    def test_full_refetch_overrides_every_condition(self):
        self.assertTrue(
            should_fetch_details(archived_item(), stored_row(), full_refetch=True)
        )


class TheComparisonUsesTheColumnsTheSyncWritesTests(unittest.TestCase):
    """The predicate must read a feed item the way the pipeline writes it.

    `normalize_for_db` owns which raw feed key means which column — `title` or
    `Rubrik`, `end_date` or `Slutdatum` or `Röstning avslutad`. A predicate
    holding a second copy of that mapping would drift silently, and it can
    drift in the *unsafe* direction: two keys that both resolve to None compare
    equal, which reads as "unchanged" and skips.
    """

    def test_every_compared_column_is_one_normalize_for_db_produces(self):
        from etl.transform.detail_skip import COMPARED_COLUMNS
        from etl.transform.normalize import normalize_for_db

        produced = normalize_for_db(archived_item(), municipality_safe_name="x")

        for column in COMPARED_COLUMNS + ("end_date", "voting_active"):
            with self.subTest(column=column):
                self.assertIn(column, produced)

    def test_a_feed_using_the_other_key_spelling_is_still_compared(self):
        """Rubrik/Slutdatum is Göteborg's shape, and Göteborg is exempt today.

        Pinned anyway: if the predicate ever stopped going through
        `normalize_for_db`, this is the case that would start reading every
        title as None and skipping on a comparison of two absences.
        """
        item = {
            "proposal_id": "4711",
            "Rubrik": "Bygg en cykelbana längs Runn",
            "raw_decision": "Bifallen",
            "Slutdatum": "2025-03-01",
            "voting_active": False,
        }

        self.assertFalse(should_fetch_details(item, stored_row()))
        self.assertTrue(
            should_fetch_details(item, stored_row(title="Något helt annat"))
        )


if __name__ == "__main__":
    unittest.main()
