"""Skipping an unchanged Avslutat förslags detail page costs nothing (ADR 0013).

Three things have to hold, and they are not the same thing:

1. the detail page is genuinely not requested, and `--full` puts it back;
2. the row written by a skip is the row a fetch finding nothing changed would
   have written — same columns, same values, same `content_hash`;
3. the skip deletes nothing. `apply_proposal_files` and `drop_mirrored_files`
   are delete paths, the second of which will list and empty a matter's whole
   bucket prefix when the JSON has no `storage_path` left, and those objects
   are recoverable from nowhere. So the assertions here are on the object
   store, not only on the row.
"""

from __future__ import annotations

import unittest

from fakes import FakeConn, FakeObjectStore

from etl.extract.url_fetch import fetch_municipality_for_sync
from etl.load.proposals_store import MemoryProposalsStore
from etl.transform.amne import prepare_sync_row
from jobs.sync_proposals import prepare_proposal_for_sync

MUNICIPALITY = "falun-2080"
BASE_URL = "https://forslag.example.se/forslag"
ACTIVE_URL = f"{BASE_URL}/activedata/1"
ARCHIVED_URL = f"{BASE_URL}/archiveddata/1"

UNCHANGED = "unchanged-avslutat"
EDITED = "edited-avslutat"
AKTIVT = "aktivt-forslag"

STORAGE_PATH = f"{MUNICIPALITY}/{UNCHANGED}/0-underlag.pdf"


class FeedResponse:
    def __init__(self, rows):
        self._rows = rows

    def raise_for_status(self):
        return None

    def json(self):
        return {"rows": self._rows}


class DetailResponse:
    text = (
        "<html><body><p><strong>Beskrivning</strong> Freshly fetched text"
        "</p></body></html>"
    )

    def raise_for_status(self):
        return None


class RecordingPortal:
    """Both list feeds, plus a detail page that records every request."""

    def __init__(self):
        self.detail_requests: list[str] = []

    def __call__(self, url, timeout=30):
        if "activedata" in url:
            return FeedResponse([[AKTIVT, "Ett aktivt förslag", "2026-12-01", 3]])
        if "archiveddata" in url:
            return FeedResponse(
                [
                    [UNCHANGED, "Ett avslutat förslag", "Bifallen", "2025-03-01", 214],
                    [EDITED, "Ett redigerat förslag", "Bifallen", "2025-03-01", 12],
                ]
            )
        self.detail_requests.append(url.rsplit("/", 1)[-1])
        return DetailResponse()


def stored_state() -> dict:
    """What the database already holds, keyed as `sync_one_municipality` keys it."""
    return {
        UNCHANGED: {
            "matter_id": UNCHANGED,
            "content_hash": "a" * 64,
            "title": "Ett avslutat förslag",
            "raw_decision": "Bifallen",
            "end_date": "2025-03-01T00:00:00Z",
            "voting_active": False,
            "description": "Previously fetched description",
            "summary": None,
            "files": [{"name": "underlag.pdf", "source_url": f"{BASE_URL}/file/1"}],
        },
        EDITED: {
            "matter_id": EDITED,
            "content_hash": "b" * 64,
            # The Kommun rewrote the title, so this one must be fetched.
            "title": "Ett förslag under annat namn",
            "raw_decision": "Bifallen",
            "end_date": "2025-03-01T00:00:00Z",
            "voting_active": False,
            "description": "Previously fetched description",
            "summary": None,
            "files": [],
        },
        AKTIVT: {
            "matter_id": AKTIVT,
            "content_hash": "c" * 64,
            "title": "Ett aktivt förslag",
            "raw_decision": None,
            "end_date": "2026-12-01T00:00:00Z",
            "voting_active": True,
            "description": "Previously fetched description",
            "summary": None,
            "files": [],
        },
    }


def fetch(existing_state, *, full_refetch=False):
    portal = RecordingPortal()
    result = fetch_municipality_for_sync(
        MUNICIPALITY,
        {"active_url": ACTIVE_URL, "archived_url": ARCHIVED_URL, "base_url": BASE_URL},
        http_get=portal,
        existing_state=existing_state,
        full_refetch=full_refetch,
    )
    return portal, {item["proposal_id"]: item for item in result.proposals}


class TheDetailPageIsNotRequestedTests(unittest.TestCase):
    def test_only_the_forslag_with_a_reason_to_change_are_fetched(self):
        portal, items = fetch(stored_state())

        self.assertEqual(sorted(portal.detail_requests), sorted([AKTIVT, EDITED]))
        self.assertTrue(items[UNCHANGED]["_detail_fetch_skipped"])
        self.assertFalse(items[EDITED]["_detail_fetch_skipped"])
        self.assertFalse(items[AKTIVT]["_detail_fetch_skipped"])

    def test_a_skipped_forslag_is_not_marked_as_a_failed_fetch(self):
        """`_detail_fetch_succeeded=False` means the page was unavailable.

        A skip must not borrow that flag: `prepare_proposal_for_sync` branches
        on it to withhold columns, and a skipped Förslag has to write them.
        """
        _portal, items = fetch(stored_state())

        self.assertNotIn("_detail_fetch_succeeded", items[UNCHANGED])
        self.assertTrue(items[EDITED]["_detail_fetch_succeeded"])

    def test_full_refetch_puts_every_detail_page_back(self):
        portal, items = fetch(stored_state(), full_refetch=True)

        self.assertEqual(sorted(portal.detail_requests), sorted([AKTIVT, EDITED, UNCHANGED]))
        self.assertFalse(items[UNCHANGED]["_detail_fetch_skipped"])

    def test_without_stored_rows_nothing_is_skipped(self):
        """An ops one-off that passes no state still gets a complete fetch."""
        portal, items = fetch(None)

        self.assertEqual(sorted(portal.detail_requests), sorted([AKTIVT, EDITED, UNCHANGED]))
        self.assertFalse(items[UNCHANGED]["_detail_fetch_skipped"])


def prepared_row(*, skipped: bool, storage, existing):
    """One Avslutat förslag through the transform, skipped or fetched."""
    row = {
        "municipality_safe_name": MUNICIPALITY,
        "matter_id": UNCHANGED,
        "title": "Ett avslutat förslag",
        "raw_decision": "Bifallen",
        "end_date": "2025-03-01T00:00:00Z",
        "votes": 214,
        "voting_active": False,
        "standardized_decision": "Bifallen",
        "concerns": None,
        "send_to": None,
        "rostlank": f"{BASE_URL}/show/{UNCHANGED}",
    }
    if skipped:
        # What the extractor hands over for a skip: the list feed's fields and
        # nothing from a detail page, because none was read.
        row.update(description=None, summary=None, files=[])
    else:
        # What a detail fetch that found nothing changed hands over.
        row.update(
            description=existing["description"],
            summary=existing["summary"],
            files=[{"name": "underlag.pdf", "url": f"{BASE_URL}/file/1"}],
        )
    return prepare_proposal_for_sync(
        row,
        existing=existing,
        detail_fetch_succeeded=not skipped,
        detail_fetch_skipped=skipped,
        storage=storage,
        in_active_feed=False,
    )


def existing_avslutat(files):
    stored = prepare_sync_row(
        {
            "municipality_safe_name": MUNICIPALITY,
            "matter_id": UNCHANGED,
            "title": "Ett avslutat förslag",
            "raw_decision": "Bifallen",
            "voting_active": False,
            "description": "Previously fetched description",
            "summary": None,
            "files": files,
        }
    )
    stored["end_date"] = "2025-03-01T00:00:00Z"
    return stored


class ASkipWritesWhatAFetchWouldHaveWrittenTests(unittest.TestCase):
    def test_the_skipped_row_matches_the_fetched_row_column_for_column(self):
        """The safety argument, as an assertion.

        If these two ever diverge, some column is being written differently
        depending on whether we happened to read a page that said the same
        thing — which is the ADR 0008 ownership failure this change is most
        likely to cause.
        """
        files = [{"name": "underlag.pdf", "source_url": f"{BASE_URL}/file/1"}]

        skipped = prepared_row(
            skipped=True,
            storage=FakeObjectStore(),
            existing=existing_avslutat(files),
        )
        fetched = prepared_row(
            skipped=False,
            storage=FakeObjectStore(),
            existing=existing_avslutat(files),
        )

        self.assertEqual(skipped, fetched)

    def test_a_skipped_forslag_keeps_the_description_it_already_had(self):
        skipped = prepared_row(
            skipped=True,
            storage=FakeObjectStore(),
            existing=existing_avslutat([]),
        )

        self.assertEqual(skipped["description"], "Previously fetched description")
        self.assertEqual(
            skipped["content_hash"], existing_avslutat([])["content_hash"]
        )

    def test_a_skipped_forslag_is_not_queued_for_a_needless_re_embed(self):
        """Its text did not change, so nothing downstream should think it did."""
        existing = existing_avslutat([])
        existing["has_embedding"] = True
        existing["needs_embed"] = False

        skipped = prepared_row(
            skipped=True, storage=FakeObjectStore(), existing=existing
        )

        self.assertFalse(skipped["needs_embed"])


class ASkipDeletesNothingTests(unittest.TestCase):
    """The delete paths are silent: `drop_mirrored_files` logs and carries on.

    So nothing raises when a skip destroys an object, and the only way to catch
    it is to look in the bucket.
    """

    def test_mirrored_objects_survive_a_skip(self):
        stored_files = [
            {
                "name": "underlag.pdf",
                "source_url": f"{BASE_URL}/file/1",
                "storage_path": STORAGE_PATH,
                "storage_url": f"https://storage.example/{STORAGE_PATH}",
            }
        ]
        bucket = FakeObjectStore({STORAGE_PATH: b"mirrored underlag"})

        prepared = prepared_row(
            skipped=True,
            storage=bucket,
            existing=existing_avslutat(stored_files),
        )

        self.assertEqual(bucket.removed, [])
        self.assertIn(STORAGE_PATH, bucket.objects)
        self.assertEqual(prepared["files"], stored_files)

    def test_a_skip_never_hands_an_empty_file_list_to_the_delete_path(self):
        """The specific hazard: an assumed-empty `files` emptying the prefix.

        `drop_mirrored_files` lists `{kommun}/{matter}/` and removes everything
        under it when the file list carries no `storage_path`. A skip that let
        `files` fall back to `[]` would therefore delete objects it never
        looked at — including one this bucket holds but the row does not name.
        """
        orphan = f"{MUNICIPALITY}/{UNCHANGED}/1-not-in-the-row.pdf"
        bucket = FakeObjectStore({orphan: b"mirrored but unlisted"})

        prepared = prepared_row(
            skipped=True,
            storage=bucket,
            existing=existing_avslutat([]),
        )

        self.assertEqual(bucket.removed, [])
        self.assertIn(orphan, bucket.objects)
        self.assertEqual(prepared["files"], [])


class TheThreeDetailOutcomesAreReadInOnePlaceTests(unittest.TestCase):
    """Three states on two flags, so nothing may infer one from a default.

    A skipped item carries `_detail_fetch_skipped` and *no*
    `_detail_fetch_succeeded`, because nothing was asked and neither True nor
    False describes that. The `.get(..., True)` default is still needed — a
    payload landed before this flag existed really did fetch everything — so
    the two flags have to be resolved together rather than read independently.
    """

    def test_a_skipped_item_never_reads_as_a_successful_fetch(self):
        from jobs.sync_proposals import detail_outcome

        self.assertEqual(detail_outcome({"_detail_fetch_skipped": True}), (True, False))

    def test_the_two_flags_can_never_both_be_true(self):
        """Even a payload asserting both resolves to skipped.

        Without this, the caller's correctness would rest on testing the skip
        branch first — a property of statement order rather than of the data.
        """
        from jobs.sync_proposals import detail_outcome

        self.assertEqual(
            detail_outcome(
                {"_detail_fetch_skipped": True, "_detail_fetch_succeeded": True}
            ),
            (True, False),
        )

    def test_a_fetched_and_an_unavailable_item_are_still_told_apart(self):
        from jobs.sync_proposals import detail_outcome

        self.assertEqual(detail_outcome({"_detail_fetch_succeeded": True}), (False, True))
        self.assertEqual(
            detail_outcome({"_detail_fetch_succeeded": False}), (False, False)
        )

    def test_a_payload_from_before_the_skip_existed_still_reads_as_fetched(self):
        from jobs.sync_proposals import detail_outcome

        self.assertEqual(detail_outcome({"proposal_id": "1"}), (False, True))


class TheTransformReadsCurrentEnrichmentTests(unittest.TestCase):
    """The skip decision and the transform need *different* reads of state.

    `prepare_sync_row` carries `summary_status`, `summary_attempts` and
    `needs_embed` forward out of `existing`, and those belong to the separable
    embed/classify job (ADR 0003). A snapshot taken before a multi-minute
    detail walk would roll back whatever that job finished while we fetched, so
    the transform's read must happen after the fetch — even though the skip
    decision's read must happen before it.
    """

    def test_state_is_read_again_after_the_fetch_rather_than_reused(self):
        from etl.load.sync_runs_store import MemorySyncRunsStore
        from jobs.sync_proposals import (
            DIRECT_TO_DATABASE,
            RawFetch,
            sync_one_municipality,
        )

        events: list[str] = []

        class WatchingStore(MemoryProposalsStore):
            def list_amne_sync_state(self, municipality_safe_name):
                events.append("read")
                return super().list_amne_sync_state(municipality_safe_name)

        store = WatchingStore(
            [
                {
                    "municipality_safe_name": MUNICIPALITY,
                    "matter_id": UNCHANGED,
                    "title": "Ett avslutat förslag",
                    "raw_decision": "Bifallen",
                    "voting_active": False,
                }
            ]
        )

        def fake_fetch(municipality, *, goteborg_api_key, strict, existing_state,
                       full_refetch):
            events.append("fetch")
            return RawFetch(
                items=[
                    {
                        "proposal_id": UNCHANGED,
                        "title": "Ett avslutat förslag",
                        "raw_decision": "Bifallen",
                        "voting_active": False,
                        "_detail_fetch_skipped": True,
                    }
                ],
                active_matter_ids=frozenset(),
                archived_matter_ids=frozenset({UNCHANGED}),
                orphan_stamp_allowed=True,
            )

        sync_one_municipality(
            {"safe_name": MUNICIPALITY, "base_url": BASE_URL},
            # fetch_municipality_context asks for the threshold, then the mappings.
            conn=FakeConn([[{"voting_threshold": 50}], []]),
            proposals_store=store,
            amnen_store=None,
            sync_runs=MemorySyncRunsStore(),
            storage=FakeObjectStore(),
            write_target=DIRECT_TO_DATABASE,
            goteborg_api_key=None,
            strict=False,
            fetch=fake_fetch,
        )

        self.assertEqual(
            events,
            ["read", "fetch", "read"],
            "one read before the fetch for the skip decision, one after it so"
            " the transform writes back from current ADR 0003 enrichment",
        )


class TheSkipCountReachesSyncRunsTests(unittest.TestCase):
    def test_the_run_records_how_many_detail_pages_it_did_not_fetch(self):
        from jobs.sync_proposals import RawFetch

        raw = RawFetch(
            items=[
                {"proposal_id": UNCHANGED, "_detail_fetch_skipped": True},
                {"proposal_id": EDITED, "_detail_fetch_skipped": False},
                {"proposal_id": AKTIVT, "_detail_fetch_skipped": False},
            ],
            active_matter_ids=frozenset({AKTIVT}),
            archived_matter_ids=frozenset({UNCHANGED, EDITED}),
            orphan_stamp_allowed=True,
        )

        self.assertEqual(raw.details_skipped, 1)

    def test_the_count_survives_the_payload_round_trip(self):
        """It is read off the landed payload, which is the auditable copy."""
        from jobs.sync_proposals import RawFetch

        raw = RawFetch(
            items=[{"proposal_id": UNCHANGED, "_detail_fetch_skipped": True}],
            active_matter_ids=frozenset(),
            archived_matter_ids=frozenset({UNCHANGED}),
            orphan_stamp_allowed=True,
        )

        self.assertEqual(RawFetch.from_payload(raw.as_payload()).details_skipped, 1)

    def test_a_goteborg_style_fetch_skips_nothing(self):
        """One unified feed, no per-Förslag detail page, nothing to skip."""
        from jobs.sync_proposals import RawFetch

        raw = RawFetch(
            items=[{"proposal_id": "gbg-1", "voting_active": False}],
            active_matter_ids=frozenset(),
            archived_matter_ids=frozenset({"gbg-1"}),
            orphan_stamp_allowed=True,
        )

        self.assertEqual(raw.details_skipped, 0)


if __name__ == "__main__":
    unittest.main()
