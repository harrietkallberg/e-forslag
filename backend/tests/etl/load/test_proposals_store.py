"""ProposalsStore seams: paginated fetch, Ämne sync-state, GBG exemplars (#38)."""

import unittest

from etl.load.proposals_store import (
    MemoryProposalsStore,
    SupabaseProposalsStore,
    _supabase_fetch_all,
)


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


class MemoryAmneSyncStateTests(unittest.TestCase):
    def test_sync_state_exposes_embedding_for_presence(self):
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
        self.assertEqual(state[0]["embedding"], [0.1])
        self.assertNotIn("has_embedding", state[0])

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