"""Detail-page failures preserve known Förslag state without blocking list sync (#87)."""

import unittest
from unittest.mock import MagicMock

from etl.load.proposals_store import MemoryProposalsStore
from etl.load.reconcile import sync_municipality_direct
from etl.transform.amne import CURRENT_SUMMARY_VERSION, prepare_sync_row
from jobs.sync_proposals import admin_sync_payload


MUNICIPALITY = "ljusdal-2161"
MATTER_ID = "known-proposal"
STORAGE_PATH = f"{MUNICIPALITY}/{MATTER_ID}/0-proposal.pdf"
FILES = [
    {
        "name": "proposal.pdf",
        "source_url": "https://example.se/file/1",
        "storage_path": STORAGE_PATH,
        "storage_url": f"https://storage.example/{STORAGE_PATH}",
    }
]
ORPHAN_FALLBACK = {"standardized_decision": "Ej längre listad"}


class FakeBucket:
    def __init__(self):
        self.objects = {STORAGE_PATH: b"previously mirrored proposal"}

    def list(self, prefix=""):
        return [
            {"name": path.rsplit("/", 1)[-1]}
            for path in self.objects
            if path.startswith(prefix.rstrip("/") + "/")
        ]

    def remove(self, paths):
        for path in paths:
            self.objects.pop(path, None)


class MixedColumnBulkStore(MemoryProposalsStore):
    """Model PostgREST bulk upsert: missing values inherit the batch column set."""

    def upsert(self, municipality_safe_name, rows):
        columns = set().union(*(row.keys() for row in rows))
        normalized = [{column: row.get(column) for column in columns} for row in rows]
        return super().upsert(municipality_safe_name, normalized)


def existing_proposal():
    source = {
        "municipality_safe_name": MUNICIPALITY,
        "matter_id": MATTER_ID,
        "title": "Known proposal",
        "votes": 3,
        "voting_active": True,
        "standardized_decision": "Röstning pågår",
        "description": "Previously fetched description",
        "summary": "Previously fetched source summary",
        "files": FILES,
    }
    existing = prepare_sync_row(source)
    existing.update(
        {
            "classification_summary": "Generated classification summary",
            "public_summary": "Generated public summary",
            "summary_status": "complete",
            "summary_status_reason": "Previously completed",
            "summary_attempts": 2,
            "summary_version": CURRENT_SUMMARY_VERSION,
            "amne": "Trafik",
            "embedding": [0.1, 0.2],
            "needs_embed": False,
        }
    )
    return existing


class PrepareProposalForSyncTests(unittest.TestCase):
    def test_goteborg_attachment_behavior_is_unchanged_by_standard_detail_cleanup(self):
        from jobs.sync_proposals import prepare_proposal_for_sync

        previous = existing_proposal()
        previous["municipality_safe_name"] = "goteborg-1480"
        store = MemoryProposalsStore([previous])
        bucket = FakeBucket()
        supabase = MagicMock()
        supabase.storage.from_.return_value = bucket
        incoming = {
            "municipality_safe_name": "goteborg-1480",
            "matter_id": MATTER_ID,
            "title": "Known proposal",
            "votes": 12,
            "voting_active": True,
            "standardized_decision": "Röstning pågår",
            "description": None,
            "summary": None,
            "files": [],
        }

        prepare_proposal_for_sync(
            incoming,
            existing=store.list_amne_sync_state("goteborg-1480")[0],
            detail_fetch_succeeded=True,
            supabase=supabase,
            in_active_feed=True,
            mirror_concerns=True,
        )

        self.assertIn(STORAGE_PATH, bucket.objects)

    def test_direct_write_separates_failed_details_from_successfully_changed_bulk_rows(self):
        existing = existing_proposal()
        store = MixedColumnBulkStore([existing])
        failed_detail_row = {
            "matter_id": MATTER_ID,
            "title": "Known proposal",
            "votes": 11,
            "voting_active": True,
            "standardized_decision": "Röstning pågår",
            "description": existing["description"],
            "summary": existing["summary"],
            "files": existing["files"],
        }
        successfully_changed_row = {
            "matter_id": "changed-proposal",
            "title": "Successfully changed proposal",
            "votes": 4,
            "voting_active": True,
            "standardized_decision": "Röstning pågår",
            "description": "Newly fetched description",
            "summary": None,
            "files": [],
            "classification_summary": None,
            "public_summary": None,
            "summary_status": "pending",
        }

        sync_municipality_direct(
            store,
            municipality_safe_name=MUNICIPALITY,
            rows=[failed_detail_row, successfully_changed_row],
            active_matter_ids={MATTER_ID, "changed-proposal"},
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
            orphan_fallback=ORPHAN_FALLBACK,
        )

        saved = store.get(MUNICIPALITY, MATTER_ID)
        self.assertEqual(saved["classification_summary"], existing["classification_summary"])
        self.assertEqual(saved["public_summary"], existing["public_summary"])
        self.assertEqual(saved["summary_status"], existing["summary_status"])

    def test_failed_details_preserve_generated_lifecycle_even_when_list_title_changes(self):
        from jobs.sync_proposals import prepare_proposal_for_sync

        previous = existing_proposal()
        store = MemoryProposalsStore([previous])
        incoming = {
            "municipality_safe_name": MUNICIPALITY,
            "matter_id": MATTER_ID,
            "title": "Updated trustworthy list title",
            "votes": 12,
            "voting_active": True,
            "standardized_decision": "Röstning pågår",
            "description": None,
            "summary": None,
            "files": [],
        }

        prepared = prepare_proposal_for_sync(
            incoming,
            existing=store.list_amne_sync_state(MUNICIPALITY)[0],
            detail_fetch_succeeded=False,
            supabase=MagicMock(),
            in_active_feed=True,
        )
        store.upsert(MUNICIPALITY, [prepared])
        saved = store.get(MUNICIPALITY, MATTER_ID)

        self.assertEqual(saved["title"], "Updated trustworthy list title")
        for field in (
            "classification_summary",
            "public_summary",
            "summary_status",
            "summary_status_reason",
            "summary_attempts",
            "summary_version",
            "summary_source_hash",
            "content_hash",
            "needs_embed",
        ):
            self.assertEqual(saved[field], previous[field], field)

    def test_successfully_empty_details_replace_old_content_and_reset_generated_summaries(self):
        from jobs.sync_proposals import prepare_proposal_for_sync

        previous = existing_proposal()
        store = MemoryProposalsStore([previous])
        bucket = FakeBucket()
        supabase = MagicMock()
        supabase.storage.from_.return_value = bucket
        incoming = {
            "municipality_safe_name": MUNICIPALITY,
            "matter_id": MATTER_ID,
            "title": "Known proposal",
            "votes": 12,
            "voting_active": True,
            "standardized_decision": "Röstning pågår",
            "description": None,
            "summary": None,
            "files": [],
        }

        prepared = prepare_proposal_for_sync(
            incoming,
            existing=store.list_amne_sync_state(MUNICIPALITY)[0],
            detail_fetch_succeeded=True,
            supabase=supabase,
            in_active_feed=True,
        )
        store.upsert(MUNICIPALITY, [prepared])
        saved = store.get(MUNICIPALITY, MATTER_ID)

        self.assertIsNone(saved["description"])
        self.assertIsNone(saved["summary"])
        self.assertEqual(saved["files"], [])
        self.assertIsNone(saved["classification_summary"])
        self.assertIsNone(saved["public_summary"])
        self.assertEqual(saved["summary_status"], "pending")
        self.assertEqual(saved["summary_attempts"], 0)
        self.assertNotEqual(saved["content_hash"], previous["content_hash"])
        self.assertNotIn(STORAGE_PATH, bucket.objects)

    def test_list_only_proposal_is_enriched_when_its_details_eventually_succeed(self):
        from jobs.sync_proposals import prepare_proposal_for_sync

        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": MUNICIPALITY,
                    "matter_id": "new-proposal",
                    "title": "New proposal",
                    "votes": 7,
                    "voting_active": True,
                    "standardized_decision": "Röstning pågår",
                }
            ]
        )
        incoming = {
            "municipality_safe_name": MUNICIPALITY,
            "matter_id": "new-proposal",
            "title": "New proposal",
            "votes": 8,
            "voting_active": True,
            "standardized_decision": "Röstning pågår",
            "description": "Successfully fetched on the next sync",
            "summary": "Source summary",
            "files": [],
        }

        prepared = prepare_proposal_for_sync(
            incoming,
            existing=store.list_amne_sync_state(MUNICIPALITY)[0],
            detail_fetch_succeeded=True,
            supabase=MagicMock(),
            in_active_feed=True,
        )

        self.assertEqual(prepared["description"], "Successfully fetched on the next sync")
        self.assertEqual(prepared["summary"], "Source summary")
        self.assertEqual(prepared["summary_status"], "pending")
        self.assertIn("content_hash", prepared)

    def test_failed_archived_details_preserve_attachment_provenance_but_demirror_files(self):
        from jobs.sync_proposals import prepare_proposal_for_sync

        store = MemoryProposalsStore([existing_proposal()])
        bucket = FakeBucket()
        supabase = MagicMock()
        supabase.storage.from_.return_value = bucket
        incoming = {
            "municipality_safe_name": MUNICIPALITY,
            "matter_id": MATTER_ID,
            "title": "Known proposal",
            "votes": 12,
            "voting_active": False,
            "standardized_decision": "Utredning pågår",
            "description": None,
            "summary": None,
            "files": [],
        }

        prepared = prepare_proposal_for_sync(
            incoming,
            existing=store.list_amne_sync_state(MUNICIPALITY)[0],
            detail_fetch_succeeded=False,
            supabase=supabase,
            in_active_feed=False,
        )

        self.assertEqual(prepared["description"], "Previously fetched description")
        self.assertEqual(prepared["summary"], "Previously fetched source summary")
        self.assertEqual(
            prepared["files"],
            [{"name": "proposal.pdf", "source_url": "https://example.se/file/1"}],
        )
        self.assertFalse(prepared["voting_active"])
        self.assertNotIn(STORAGE_PATH, bucket.objects)

    def test_repeated_detail_failure_keeps_a_previously_list_only_proposal_unknown(self):
        from jobs.sync_proposals import prepare_proposal_for_sync

        existing = {
            "municipality_safe_name": MUNICIPALITY,
            "matter_id": "new-proposal",
            "title": "New proposal",
            "votes": 7,
            "voting_active": True,
            "standardized_decision": "Röstning pågår",
        }
        store = MemoryProposalsStore([existing])
        incoming = {
            **existing,
            "votes": 8,
            "description": None,
            "summary": None,
            "files": [],
        }

        prepared = prepare_proposal_for_sync(
            incoming,
            existing=store.list_amne_sync_state(MUNICIPALITY)[0],
            detail_fetch_succeeded=False,
            supabase=MagicMock(),
            in_active_feed=True,
        )

        self.assertEqual(prepared["votes"], 8)
        self.assertNotIn("description", prepared)
        self.assertNotIn("summary", prepared)
        self.assertNotIn("files", prepared)
        self.assertNotIn("content_hash", prepared)
        self.assertNotIn("summary_status", prepared)

    def test_new_proposal_with_failed_details_remains_list_only_until_a_later_sync(self):
        from jobs.sync_proposals import prepare_proposal_for_sync

        incoming = {
            "municipality_safe_name": MUNICIPALITY,
            "matter_id": "new-proposal",
            "title": "New proposal discovered in the active feed",
            "votes": 7,
            "voting_active": True,
            "standardized_decision": "Röstning pågår",
            "description": None,
            "summary": None,
            "files": [],
        }

        prepared = prepare_proposal_for_sync(
            incoming,
            existing=None,
            detail_fetch_succeeded=False,
            supabase=MagicMock(),
            in_active_feed=True,
        )

        self.assertEqual(prepared["title"], incoming["title"])
        self.assertEqual(prepared["votes"], 7)
        self.assertTrue(prepared["voting_active"])
        for unknown_field in (
            "description",
            "summary",
            "files",
            "content_hash",
            "summary_source_hash",
            "summary_status",
            "summary_version",
            "summary_attempts",
            "classification_summary",
            "public_summary",
            "needs_embed",
        ):
            self.assertNotIn(unknown_field, prepared, unknown_field)

    def test_failed_active_details_preserve_known_content_and_mirrors_at_both_write_boundaries(
        self,
    ):
        from jobs.sync_proposals import prepare_proposal_for_sync

        for write_mode in ("direct", "api"):
            with self.subTest(write_mode=write_mode):
                existing = existing_proposal()
                store = MemoryProposalsStore([existing])
                bucket = FakeBucket()
                supabase = MagicMock()
                supabase.storage.from_.return_value = bucket
                incoming = {
                    "municipality_safe_name": MUNICIPALITY,
                    "matter_id": MATTER_ID,
                    "title": "Known proposal",
                    "votes": 11,
                    "voting_active": True,
                    "standardized_decision": "Röstning pågår",
                    "description": None,
                    "summary": None,
                    "files": [],
                }

                prepared = prepare_proposal_for_sync(
                    incoming,
                    existing=store.list_amne_sync_state(MUNICIPALITY)[0],
                    detail_fetch_succeeded=False,
                    supabase=supabase,
                    in_active_feed=True,
                )

                if write_mode == "direct":
                    sync_municipality_direct(
                        store,
                        municipality_safe_name=MUNICIPALITY,
                        rows=[prepared],
                        active_matter_ids={MATTER_ID},
                        archived_matter_ids=set(),
                        orphan_stamp_allowed=True,
                        orphan_fallback=ORPHAN_FALLBACK,
                    )
                else:
                    payload = admin_sync_payload(
                        municipality_safe_name=MUNICIPALITY,
                        rows=[prepared],
                        active_matter_ids={MATTER_ID},
                        archived_matter_ids=set(),
                        orphan_stamp_allowed=True,
                        orphan_fallback=ORPHAN_FALLBACK,
                    )
                    store.upsert(MUNICIPALITY, payload["rows"])

                saved = store.get(MUNICIPALITY, MATTER_ID)
                self.assertEqual(saved["votes"], 11)
                for field in (
                    "description",
                    "summary",
                    "files",
                    "classification_summary",
                    "public_summary",
                    "summary_status",
                    "summary_status_reason",
                    "summary_attempts",
                    "summary_version",
                    "summary_source_hash",
                    "content_hash",
                    "amne",
                    "embedding",
                    "needs_embed",
                ):
                    self.assertEqual(saved[field], existing[field], field)
                self.assertIn(STORAGE_PATH, bucket.objects)
