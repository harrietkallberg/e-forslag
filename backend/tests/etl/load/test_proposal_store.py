"""ProposalsStore seams: paginated fetch, Ämne sync-state, GBG exemplars (#38)."""

import unittest

from etl.load.proposals_store import (
    MemoryProposalsStore,
    SupabaseProposalsStore,
    _supabase_fetch_all,
)


def _select_recording_store():
    selects = []

    class Query:
        def select(self, cols, *_a, **_kw):
            selects.append(cols)
            return self

        def eq(self, *_a, **_kw):
            return self

        def range(self, start, end):
            return self

        def execute(self):
            class Resp:
                data = []

            return Resp()

    class FakeSupabase:
        def table(self, _name):
            return Query()

    return SupabaseProposalsStore(FakeSupabase()), selects


class SupabasePaginationTests(unittest.TestCase):
    def test_fetch_all_pages_until_short_page(self):
        pages = {
            (0, 1): [{"id": 1}, {"id": 2}],
            (2, 3): [{"id": 3}, {"id": 4}],
            (4, 5): [{"id": 5}],
        }
        calls = []

        class Query:
            def range(self, start, end):
                calls.append((start, end))
                self._key = (start, end)
                return self

            def execute(self):
                class Resp:
                    pass

                resp = Resp()
                resp.data = pages[self._key]
                return resp

        rows = _supabase_fetch_all(lambda: Query(), page_size=2)
        self.assertEqual([r["id"] for r in rows], [1, 2, 3, 4, 5])
        self.assertEqual(calls, [(0, 1), (2, 3), (4, 5)])


class SupabaseProposalsStoreListByMunicipalityTests(unittest.TestCase):
    def test_list_by_municipality_pages_past_the_1000_row_cap(self):
        """Regression test for the P1 Greptile flagged: list_by_municipality
        must page via _supabase_fetch_all, not a single .execute(). Otherwise
        catalogs >1000 rows silently truncate, and reconcile_municipality
        incorrectly deactivates still-active proposals beyond the cap."""
        first_page = [{"matter_id": str(i)} for i in range(1000)]
        second_page = [{"matter_id": "1000"}]
        pages = {(0, 999): first_page, (1000, 1999): second_page}
        calls = []

        class Query:
            def select(self, *_a, **_kw):
                return self

            def eq(self, *_a, **_kw):
                return self

            def range(self, start, end):
                calls.append((start, end))
                self._key = (start, end)
                return self

            def execute(self):
                class Resp:
                    pass

                resp = Resp()
                resp.data = pages[self._key]
                return resp

        class FakeSupabase:
            def table(self, _name):
                return Query()

        store = SupabaseProposalsStore(FakeSupabase())
        rows = store.list_by_municipality("big-municipality")

        self.assertEqual(len(rows), 1001)
        self.assertEqual(calls, [(0, 999), (1000, 1999)])


class SupabaseAmneSyncStateTests(unittest.TestCase):
    def test_sync_state_selects_existing_detail_content_and_attachment_metadata(self):
        store, selects = _select_recording_store()

        store.list_amne_sync_state("umea-2480")

        columns = {column.strip() for column in selects[0].split(",")}
        self.assertTrue({"description", "summary", "files"}.issubset(columns))

    def test_list_amne_sync_state_selects_presence_not_embedding_vector(self):
        store, selects = _select_recording_store()
        store.list_amne_sync_state("umea-2480")

        self.assertEqual(len(selects), 1)
        columns = [c.strip() for c in selects[0].split(",")]
        self.assertIn("has_embedding", columns)
        self.assertIn("summary_status", columns)
        self.assertIn("summary_source_hash", columns)
        self.assertNotIn("embedding", columns)

    def test_list_gbg_exemplars_still_selects_embedding_vectors(self):
        store, selects = _select_recording_store()
        store.list_gbg_exemplars()

        self.assertEqual(len(selects), 1)
        columns = [c.strip() for c in selects[0].split(",")]
        self.assertIn("embedding", columns)


class MemoryAmneSyncStateTests(unittest.TestCase):
    def test_sync_state_exposes_existing_detail_content_and_attachment_metadata(self):
        files = [{"name": "proposal.pdf", "source_url": "https://example.se/file/1"}]
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "existing",
                    "description": "Previously fetched description",
                    "summary": "Previously fetched source summary",
                    "files": files,
                }
            ]
        )

        state = store.list_amne_sync_state("umea-2480")[0]

        self.assertEqual(state["description"], "Previously fetched description")
        self.assertEqual(state["summary"], "Previously fetched source summary")
        self.assertEqual(state["files"], files)

    def test_sync_state_exposes_presence_without_embedding_vector(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "goteborg-1480",
                    "matter_id": "1",
                    "content_hash": "abc",
                    "needs_embed": True,
                    "embedding": [0.1],
                    "concerns": "Trafik",
                    "amne": "Trafik",
                }
            ]
        )
        state = store.list_amne_sync_state("goteborg-1480")
        self.assertEqual(len(state), 1)
        self.assertTrue(state[0]["has_embedding"])
        self.assertNotIn("embedding", state[0])

    def test_sync_state_reports_missing_embedding_as_absent(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "2",
                    "content_hash": "abc",
                    "needs_embed": False,
                    "embedding": None,
                    "concerns": None,
                    "amne": None,
                }
            ]
        )
        state = store.list_amne_sync_state("umea-2480")
        self.assertEqual(len(state), 1)
        self.assertFalse(state[0]["has_embedding"])
        self.assertNotIn("embedding", state[0])

    def test_sync_state_treats_empty_embedding_as_absent(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "3",
                    "content_hash": "abc",
                    "needs_embed": False,
                    "embedding": [],
                }
            ]
        )
        state = store.list_amne_sync_state("umea-2480")
        self.assertFalse(state[0]["has_embedding"])
        self.assertNotIn("embedding", state[0])

    def test_gbg_exemplars_default_to_goteborg_1480_only(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "goteborg-1480",
                    "matter_id": "1",
                    "concerns": "Trafik",
                    "embedding": [1.0],
                },
                {
                    "municipality_safe_name": "goteborg",
                    "matter_id": "2",
                    "concerns": "Skola",
                    "embedding": [0.0, 1.0],
                },
            ]
        )
        exemplars = store.list_gbg_exemplars()
        self.assertEqual(len(exemplars), 1)
        self.assertEqual(exemplars[0]["matter_id"], "1")

if __name__ == "__main__":
    unittest.main()
