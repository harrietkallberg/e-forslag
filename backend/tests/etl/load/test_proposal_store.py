"""ProposalsStore seams: the ownership split, Ämne sync-state, GBG exemplars (#38).

Two halves. Field routing and Status resolution are pure, and run everywhere.
The adapter itself is tested against a real Postgres in a throwaway schema —
the whole point of the cutover is the SQL, and a hand-rolled psycopg fake would
only prove that the fake agrees with itself. Those tests skip without
DATABASE_URL_UNPOOLED, which is the case in CI.
"""

import unittest

from neon_test_schema import connect_to_temporary_schema, drop_schema, needs_database

from etl.load.proposals_store import (
    MemoryProposalsStore,
    NeonProposalsStore,
    split_fields,
)


class SplitFieldsTests(unittest.TestCase):
    def test_source_owned_columns_go_to_proposals(self):
        source, enrichment = split_fields({"title": "T", "voting_active": True})
        self.assertEqual(source, {"title": "T", "voting_active": True})
        self.assertEqual(enrichment, {})

    def test_derived_columns_go_to_proposal_enrichment(self):
        source, enrichment = split_fields({"amne": "Trafik", "needs_embed": True})
        self.assertEqual(source, {})
        self.assertEqual(enrichment, {"amne": "Trafik", "needs_embed": True})

    def test_status_is_dropped_rather_than_written(self):
        source, enrichment = split_fields(
            {"matter_id": "1", "standardized_decision": "Röstning pågår"}
        )
        self.assertEqual(source, {"matter_id": "1"})
        self.assertEqual(enrichment, {})

    def test_a_field_no_column_owns_is_an_error(self):
        with self.assertRaises(ValueError) as caught:
            split_fields({"progress_num": 2})
        self.assertIn("progress_num", str(caught.exception))


class MemoryStatusResolutionTests(unittest.TestCase):
    """The double resolves Status the way the adapter does, or it proves nothing."""

    def test_open_and_silent_is_rostning_pagar(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "falun-2080",
                    "matter_id": "1",
                    "voting_active": True,
                    "raw_decision": None,
                }
            ]
        )
        self.assertEqual(
            store.get("falun-2080", "1")["standardized_decision"], "Röstning pågår"
        )

    def test_delisting_wins_over_everything_else(self):
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "falun-2080",
                    "matter_id": "1",
                    "voting_active": True,
                    "raw_decision": None,
                    "delisted_at": "2026-01-01T00:00:00+00:00",
                }
            ]
        )
        self.assertEqual(
            store.get("falun-2080", "1")["standardized_decision"], "Ej längre listad"
        )

    def test_upsert_does_not_keep_a_status_it_was_handed(self):
        store = MemoryProposalsStore()
        store.upsert(
            "falun-2080",
            [{"matter_id": "1", "standardized_decision": "Beslut fattat"}],
        )
        self.assertIsNone(store.get("falun-2080", "1")["standardized_decision"])


@needs_database
class NeonProposalsStoreTests(unittest.TestCase):
    """The adapter against a real Postgres, in a disposable schema."""

    @classmethod
    def setUpClass(cls):
        cls.conn, cls.schema = connect_to_temporary_schema("phase1b_store")

    @classmethod
    def tearDownClass(cls):
        drop_schema(cls.conn, cls.schema)

    def setUp(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("TRUNCATE municipalities CASCADE")
            cur.execute("TRUNCATE proposal_enrichment")
            cur.execute(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name, in_system)"
                " VALUES (2080, 'falun-2080', 'Falun', true),"
                " (1480, 'goteborg-1480', 'Göteborg', true)"
            )
        self.store = NeonProposalsStore(self.conn)

    def rows(self, table, columns="*"):
        with self.conn.cursor() as cur:
            cur.execute(f"SELECT {columns} FROM {table} ORDER BY matter_id")
            return [dict(row) for row in cur.fetchall()]

    def add_mapping(self, raw, standardized, municipality="falun-2080"):
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO decision_mappings (municipality_safe_name, raw_decision,"
                " standardized_decision) VALUES (%s, %s, %s)",
                (municipality, raw, standardized),
            )

    # -- upsert -----------------------------------------------------------

    def test_upsert_splits_a_row_across_its_two_owners(self):
        self.store.upsert(
            "falun-2080",
            [
                {
                    "matter_id": "1",
                    "title": "Cykelbana",
                    "voting_active": True,
                    "files": [{"name": "a.pdf", "source_url": "https://k.se/a"}],
                    "content_hash": "abc",
                    "needs_embed": True,
                }
            ],
        )
        proposal = self.rows("proposals", "matter_id, title, voting_active, files")[0]
        self.assertEqual(proposal["title"], "Cykelbana")
        self.assertTrue(proposal["voting_active"])
        self.assertEqual(proposal["files"][0]["name"], "a.pdf")
        enrichment = self.rows(
            "proposal_enrichment", "matter_id, content_hash, needs_embed"
        )[0]
        self.assertEqual(enrichment["content_hash"], "abc")
        self.assertTrue(enrichment["needs_embed"])

    def test_upsert_never_writes_a_status(self):
        self.store.upsert(
            "falun-2080",
            [{"matter_id": "1", "standardized_decision": "Röstning pågår"}],
        )
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT count(*) AS n FROM information_schema.columns"
                " WHERE table_schema = %s AND table_name = 'proposals'"
                " AND column_name IN ('standardized_decision', 'progress_num')",
                (self.schema,),
            )
            self.assertEqual(cur.fetchone()["n"], 0)
        self.assertEqual(len(self.rows("proposals")), 1)

    def test_a_second_upsert_updates_source_columns_in_place(self):
        self.store.upsert("falun-2080", [{"matter_id": "1", "votes": 3}])
        self.store.upsert("falun-2080", [{"matter_id": "1", "votes": 9}])
        self.assertEqual(
            [r["votes"] for r in self.rows("proposals", "matter_id, votes")], [9]
        )

    def test_rostlank_is_written_once_and_never_rewritten(self):
        """ADR 0008: a Kommun editing base_url must not rewrite old vote links."""
        self.store.upsert(
            "falun-2080", [{"matter_id": "1", "rostlank": "https://old.se/show/1"}]
        )
        self.store.upsert(
            "falun-2080", [{"matter_id": "1", "rostlank": "https://new.se/show/1"}]
        )
        self.assertEqual(
            self.rows("proposals", "matter_id, rostlank")[0]["rostlank"],
            "https://old.se/show/1",
        )

    def test_a_missing_rostlank_is_still_backfilled(self):
        self.store.upsert("falun-2080", [{"matter_id": "1", "rostlank": None}])
        self.store.upsert(
            "falun-2080", [{"matter_id": "1", "rostlank": "https://k.se/show/1"}]
        )
        self.assertEqual(
            self.rows("proposals", "matter_id, rostlank")[0]["rostlank"],
            "https://k.se/show/1",
        )

    def test_rows_with_different_columns_upsert_in_one_call(self):
        self.store.upsert(
            "falun-2080",
            [
                {"matter_id": "1", "title": "A", "description": "d"},
                {"matter_id": "2", "title": "B"},
            ],
        )
        titles = {
            r["matter_id"]: r["title"] for r in self.rows("proposals", "matter_id, title")
        }
        self.assertEqual(titles, {"1": "A", "2": "B"})

    def test_a_failed_enrichment_write_rolls_back_the_proposal(self):
        """Both halves or neither: a Förslag must never be split across the
        ADR 0008 boundary, because delisted_at is a determination the view
        honours outright."""
        with self.assertRaises(Exception):
            self.store.upsert(
                "falun-2080",
                [{"matter_id": "1", "title": "T", "summary_version": "not an integer"}],
            )
        self.assertEqual(self.rows("proposals"), [])
        self.assertEqual(self.rows("proposal_enrichment"), [])

    def test_a_failed_patch_rolls_back_the_half_that_succeeded(self):
        self.store.upsert("falun-2080", [{"matter_id": "1", "votes": 1}])
        with self.assertRaises(Exception):
            self.store.patch_matter(
                "falun-2080", "1", {"votes": 2, "summary_version": "not an integer"}
            )
        self.assertEqual(self.rows("proposals", "matter_id, votes")[0]["votes"], 1)

    def test_the_connection_survives_a_failed_write(self):
        """Per-Kommun isolation: one Kommun's bad row must not take the rest of
        the run with it, which is why the connection is autocommit outside the
        explicit block."""
        with self.assertRaises(Exception):
            self.store.upsert(
                "falun-2080", [{"matter_id": "1", "summary_version": "not an integer"}]
            )
        self.store.upsert("falun-2080", [{"matter_id": "2", "title": "Next Kommun"}])
        self.assertEqual(
            [r["matter_id"] for r in self.rows("proposals", "matter_id")], ["2"]
        )

    # -- reads ------------------------------------------------------------

    def test_list_by_municipality_resolves_status_through_the_mapping(self):
        self.add_mapping("Beslutad", "Beslut fattat")
        self.store.upsert("falun-2080", [{"matter_id": "1", "raw_decision": "Beslutad"}])
        row = self.store.list_by_municipality("falun-2080")[0]
        self.assertEqual(row["standardized_decision"], "Beslut fattat")

    def test_list_by_municipality_shows_unmapped_rows_the_view_would_hide(self):
        """Reconcile has to see a Förslag proposals_public omits, or it cannot act on it."""
        self.store.upsert(
            "falun-2080", [{"matter_id": "1", "raw_decision": "Något omappat"}]
        )
        row = self.store.list_by_municipality("falun-2080")[0]
        self.assertEqual(row["matter_id"], "1")
        self.assertIsNone(row["standardized_decision"])

    def test_list_by_municipality_reads_rostning_pagar_from_voting_active(self):
        self.store.upsert("falun-2080", [{"matter_id": "1", "voting_active": True}])
        row = self.store.list_by_municipality("falun-2080")[0]
        self.assertEqual(row["standardized_decision"], "Röstning pågår")

    def test_delisting_wins_over_the_mapping(self):
        self.add_mapping("Beslutad", "Beslut fattat")
        self.store.upsert("falun-2080", [{"matter_id": "1", "raw_decision": "Beslutad"}])
        self.store.patch_matter(
            "falun-2080", "1", {"delisted_at": "2026-01-01T00:00:00+00:00"}
        )
        row = self.store.list_by_municipality("falun-2080")[0]
        self.assertEqual(row["standardized_decision"], "Ej längre listad")

    def test_clearing_delisted_at_makes_the_forslag_resolve_normally_again(self):
        """Reconcile relists a Förslag by writing NULL; the upsert must honour it."""
        self.add_mapping("Beslutad", "Beslut fattat")
        self.store.upsert("falun-2080", [{"matter_id": "1", "raw_decision": "Beslutad"}])
        self.store.patch_matter(
            "falun-2080", "1", {"delisted_at": "2026-01-01T00:00:00+00:00"}
        )
        self.store.patch_matter("falun-2080", "1", {"delisted_at": None})
        row = self.store.list_by_municipality("falun-2080")[0]
        self.assertIsNone(row["delisted_at"])
        self.assertEqual(row["standardized_decision"], "Beslut fattat")

    def test_amne_sync_state_reports_embedding_presence_not_the_vector(self):
        self.store.upsert(
            "falun-2080",
            [
                {
                    "matter_id": "1",
                    "description": "d",
                    "summary": "s",
                    "content_hash": "abc",
                }
            ],
        )
        self.store.patch_matter("falun-2080", "1", {"embedding": [0.1, 0.2]})
        state = self.store.list_amne_sync_state("falun-2080")[0]
        self.assertTrue(state["has_embedding"])
        self.assertNotIn("embedding", state)
        self.assertEqual(state["description"], "d")
        self.assertEqual(state["summary"], "s")
        self.assertEqual(state["content_hash"], "abc")

    def test_amne_sync_state_treats_a_missing_embedding_as_absent(self):
        self.store.upsert("falun-2080", [{"matter_id": "1", "content_hash": "abc"}])
        self.assertFalse(
            self.store.list_amne_sync_state("falun-2080")[0]["has_embedding"]
        )

    def test_needing_embed_splits_text_from_classify_and_only_classify_carries_vectors(self):
        self.store.upsert(
            "falun-2080",
            [
                {"matter_id": "1", "title": "needs text", "needs_embed": True},
                {"matter_id": "2", "title": "needs classify", "needs_embed": True},
            ],
        )
        self.store.patch_matter("falun-2080", "2", {"embedding": [0.5]})
        rows = {row["matter_id"]: row for row in self.store.list_needing_embed()}
        self.assertNotIn("embedding", rows["1"])
        self.assertEqual(rows["2"]["embedding"], [0.5])

    def test_needing_summary_skips_goteborg(self):
        self.store.upsert(
            "falun-2080", [{"matter_id": "1", "summary_status": "pending"}]
        )
        self.store.upsert(
            "goteborg-1480", [{"matter_id": "2", "summary_status": "pending"}]
        )
        self.assertEqual(
            [row["matter_id"] for row in self.store.list_needing_summary()], ["1"]
        )

    def test_gbg_exemplars_need_both_concerns_and_an_embedding(self):
        self.store.upsert(
            "goteborg-1480",
            [
                {"matter_id": "1", "concerns": "Trafik"},
                {"matter_id": "2", "concerns": "Skola"},
                {"matter_id": "3"},
            ],
        )
        self.store.patch_matter("goteborg-1480", "1", {"embedding": [1.0]})
        self.store.patch_matter("goteborg-1480", "3", {"embedding": [1.0]})
        self.assertEqual(
            [row["matter_id"] for row in self.store.list_gbg_exemplars()], ["1"]
        )

    # -- patch ------------------------------------------------------------

    def test_patch_matter_routes_each_field_to_its_owner(self):
        self.store.upsert("falun-2080", [{"matter_id": "1", "voting_active": True}])
        self.store.patch_matter(
            "falun-2080", "1", {"voting_active": False, "amne": "Trafik"}
        )
        self.assertFalse(
            self.rows("proposals", "matter_id, voting_active")[0]["voting_active"]
        )
        self.assertEqual(
            self.rows("proposal_enrichment", "matter_id, amne")[0]["amne"], "Trafik"
        )

    def test_patch_matter_creates_the_enrichment_row_when_there_is_none(self):
        self.store.upsert("falun-2080", [{"matter_id": "1"}])
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM proposal_enrichment")
        self.store.patch_matter("falun-2080", "1", {"needs_embed": False})
        self.assertEqual(len(self.rows("proposal_enrichment")), 1)

    def test_patch_matter_leaves_other_matters_alone(self):
        self.store.upsert(
            "falun-2080",
            [{"matter_id": "1", "votes": 1}, {"matter_id": "2", "votes": 2}],
        )
        self.store.patch_matter("falun-2080", "1", {"votes": 99})
        self.assertEqual(
            {
                r["matter_id"]: r["votes"]
                for r in self.rows("proposals", "matter_id, votes")
            },
            {"1": 99, "2": 2},
        )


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


class TheUpsertCannotMakeTheDelistingDetermination(unittest.TestCase):
    """`delisted_at` is reconcile's conclusion, not something a feed row carries.

    The sync writes what the Kommun published; delisting is what *we* concluded
    about a Förslag's absence, and `proposals_public` honours it ahead of every
    mapping. A stray value arriving on a feed row would hide a Förslag that no
    later operator edit could bring back — so the upsert refuses rather than
    trusting its caller. `patch_matter`, which is how reconcile writes, is
    unaffected.
    """

    def test_an_upsert_refuses_delisted_at(self):
        store = MemoryProposalsStore()
        with self.assertRaises(ValueError) as ctx:
            store.upsert("falun-2080", [{"matter_id": "1", "delisted_at": "2026-01-01"}])
        self.assertIn("delisted_at", str(ctx.exception))

    def test_an_upsert_refuses_last_seen_in_active_feed_at(self):
        store = MemoryProposalsStore()
        with self.assertRaises(ValueError):
            store.upsert(
                "falun-2080",
                [{"matter_id": "1", "last_seen_in_active_feed_at": "2026-01-01"}],
            )

    def test_reconcile_may_still_patch_them(self):
        store = MemoryProposalsStore(
            [{"municipality_safe_name": "falun-2080", "matter_id": "1"}]
        )
        store.patch_matter(
            "falun-2080", "1", {"delisted_at": "2026-01-01", "voting_active": False}
        )
        self.assertEqual(store.get("falun-2080", "1")["delisted_at"], "2026-01-01")

    def test_the_ordinary_sync_row_still_upserts(self):
        store = MemoryProposalsStore()
        store.upsert("falun-2080", [{"matter_id": "1", "title": "T", "amne": "Trafik"}])
        self.assertEqual(store.get("falun-2080", "1")["title"], "T")


if __name__ == "__main__":
    unittest.main()
