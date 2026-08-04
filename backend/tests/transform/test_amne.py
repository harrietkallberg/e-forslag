"""Ämne pipeline seams: GBG copy/promote, skip-unchanged, classify (#38)."""

import unittest

from src.amne import (
    MemoryAmnenStore,
    classify_amne,
    collect_promotions,
    is_goteborg_municipality,
    prepare_sync_row,
    promote_amne_label,
    run_embed_classify,
)
from src.reconcile import MemoryProposalsStore, _supabase_fetch_all, sync_municipality_direct


class PrepareSyncRowAmneCopyTests(unittest.TestCase):
    def test_usable_concerns_are_copied_into_amne(self):
        row = prepare_sync_row(
            {
                "matter_id": "1",
                "title": "Fler cykelbanor",
                "summary": "Bygg ut cykelvägar",
                "description": None,
                "concerns": "Trafik",
            },
            existing=None,
            mirror_concerns=True,
        )
        self.assertEqual(row["amne"], "Trafik")

    def test_empty_concerns_do_not_set_amne(self):
        row = prepare_sync_row(
            {
                "matter_id": "2",
                "title": "Ny park",
                "summary": "Anlägg en park",
                "description": None,
                "concerns": None,
            },
            existing=None,
        )
        self.assertNotIn("amne", row)

    def test_non_gbg_concerns_are_not_copied_into_amne(self):
        row = prepare_sync_row(
            {
                "matter_id": "2a",
                "title": "Cykel",
                "summary": "Bana",
                "description": None,
                "concerns": "Trafik",
            },
            existing=None,
            mirror_concerns=False,
        )
        self.assertNotIn("amne", row)

    def test_gbg_mirror_clears_amne_when_concerns_empty(self):
        incoming = {
            "matter_id": "2b",
            "title": "Ny park",
            "summary": "Anlägg en park",
            "description": None,
            "concerns": None,
        }
        content_hash = prepare_sync_row(incoming, existing=None)["content_hash"]
        row = prepare_sync_row(
            incoming,
            existing={
                "amne": "Park",
                "content_hash": content_hash,
                "embedding": [0.1],
                "needs_embed": False,
            },
            mirror_concerns=True,
        )
        self.assertIsNone(row["amne"])
        # Empty Gäller leaves no source label — queue classify (ADR 0003).
        self.assertTrue(row["needs_embed"])


class PromoteAmneLabelTests(unittest.TestCase):
    def test_new_galler_label_is_promoted(self):
        self.assertEqual(
            promote_amne_label("Trafik", existing_labels=frozenset()),
            "Trafik",
        )

    def test_known_galler_label_is_not_promoted_again(self):
        self.assertIsNone(
            promote_amne_label("Trafik", existing_labels=frozenset({"Trafik", "Skola"}))
        )

    def test_blank_label_is_not_promoted(self):
        self.assertIsNone(promote_amne_label("  ", existing_labels=frozenset()))

    def test_collect_promotions_dedupes_new_labels(self):
        promoted = collect_promotions(
            [
                {"concerns": "Trafik"},
                {"concerns": "Trafik"},
                {"concerns": "Skola"},
                {"concerns": None},
            ],
            existing_labels=frozenset({"Skola"}),
        )
        self.assertEqual(promoted, ["Trafik"])


class PrepareSyncRowContentHashTests(unittest.TestCase):
    def test_new_row_is_marked_needs_embed(self):
        row = prepare_sync_row(
            {
                "matter_id": "3",
                "title": "Fler bänkar",
                "summary": "Sätt ut bänkar",
                "description": None,
                "concerns": None,
            },
            existing=None,
        )
        self.assertTrue(row["needs_embed"])
        self.assertTrue(row["content_hash"])

    def test_unchanged_text_skips_reembed(self):
        incoming = {
            "matter_id": "4",
            "title": "Fler bänkar",
            "summary": "Sätt ut bänkar",
            "description": None,
            "concerns": "Park",
        }
        first = prepare_sync_row(incoming, existing=None, mirror_concerns=True)
        second = prepare_sync_row(
            incoming,
            existing={
                "content_hash": first["content_hash"],
                "embedding": [0.1, 0.2],
                "needs_embed": False,
            },
            mirror_concerns=True,
        )
        self.assertEqual(second["content_hash"], first["content_hash"])
        self.assertFalse(second["needs_embed"])
        self.assertEqual(second["amne"], "Park")

    def test_changed_text_marks_needs_embed(self):
        existing_hash = prepare_sync_row(
            {
                "matter_id": "5",
                "title": "Gammal titel",
                "summary": "Gammal text",
                "description": None,
                "concerns": None,
            },
            existing=None,
        )["content_hash"]
        row = prepare_sync_row(
            {
                "matter_id": "5",
                "title": "Ny titel",
                "summary": "Ny text",
                "description": None,
                "concerns": None,
            },
            existing={"content_hash": existing_hash, "embedding": [0.1], "needs_embed": False},
        )
        self.assertTrue(row["needs_embed"])
        self.assertNotEqual(row["content_hash"], existing_hash)

    def test_missing_embedding_marks_needs_embed_even_if_hash_matches(self):
        hashed = prepare_sync_row(
            {
                "matter_id": "6",
                "title": "Stabil titel",
                "summary": "Stabil text",
                "description": None,
                "concerns": None,
            },
            existing=None,
        )
        row = prepare_sync_row(
            {
                "matter_id": "6",
                "title": "Stabil titel",
                "summary": "Stabil text",
                "description": None,
                "concerns": None,
            },
            existing={"content_hash": hashed["content_hash"], "embedding": None, "needs_embed": False},
        )
        self.assertTrue(row["needs_embed"])

    def test_unchanged_text_preserves_pending_needs_embed(self):
        """Second sync must not clear a queue flag the embed job has not finished."""
        incoming = {
            "matter_id": "6b",
            "title": "Fler bänkar",
            "summary": "Sätt ut bänkar",
            "description": None,
            "concerns": None,
        }
        first = prepare_sync_row(incoming, existing=None)
        second = prepare_sync_row(
            incoming,
            existing={
                "content_hash": first["content_hash"],
                "embedding": [0.1, 0.2],
                "needs_embed": True,
            },
        )
        self.assertTrue(second["needs_embed"])


class GoteborgMunicipalityIdentityTests(unittest.TestCase):
    def test_only_goteborg_1480_is_goteborg(self):
        self.assertTrue(is_goteborg_municipality("goteborg-1480"))
        self.assertFalse(is_goteborg_municipality("goteborg"))
        self.assertFalse(is_goteborg_municipality("nygoteborg-9999"))
        self.assertFalse(is_goteborg_municipality("umea-2480"))
        self.assertFalse(is_goteborg_municipality(None))


class ClassifyAmneTests(unittest.TestCase):
    def test_assigns_nearest_amne_above_threshold(self):
        prototypes = {
            "Trafik": [1.0, 0.0, 0.0],
            "Skola": [0.0, 1.0, 0.0],
        }
        # Near Trafik
        self.assertEqual(
            classify_amne([0.9, 0.1, 0.0], prototypes, threshold=0.5),
            "Trafik",
        )

    def test_returns_null_when_below_threshold(self):
        prototypes = {
            "Trafik": [1.0, 0.0, 0.0],
            "Skola": [0.0, 1.0, 0.0],
        }
        # Orthogonal-ish weak match
        self.assertIsNone(
            classify_amne([0.2, 0.2, 0.9], prototypes, threshold=0.8)
        )

    def test_returns_null_when_score_equals_threshold(self):
        prototypes = {"Trafik": [1.0, 0.0, 0.0]}
        self.assertIsNone(
            classify_amne([1.0, 0.0, 0.0], prototypes, threshold=1.0)
        )

    def test_never_assigns_ovrig_annat_via_cosine(self):
        prototypes = {
            "Övrigt/annat": [1.0, 0.0, 0.0],
            "Trafik": [0.0, 1.0, 0.0],
        }
        # Nearest overall is Övrigt/annat — must stay null, not residual bucket.
        self.assertIsNone(
            classify_amne([0.95, 0.05, 0.0], prototypes, threshold=0.5)
        )

    def test_assigns_specific_amne_when_ovrig_would_otherwise_win(self):
        prototypes = {
            "Övrigt/annat": [1.0, 0.0, 0.0],
            "Trafik": [0.0, 1.0, 0.0],
        }
        self.assertEqual(
            classify_amne([0.05, 0.95, 0.0], prototypes, threshold=0.5),
            "Trafik",
        )


class RecordingEmbedder:
    def __init__(self, vectors_by_text):
        self.vectors_by_text = dict(vectors_by_text)
        self.calls = []

    def embed(self, text):
        self.calls.append(text)
        return list(self.vectors_by_text[text])


class BatchRecordingEmbedder:
    def __init__(self, vectors_by_text):
        self.vectors_by_text = dict(vectors_by_text)
        self.batch_calls = []

    def embed(self, text):
        return self.embed_many([text])[0]

    def embed_many(self, texts):
        self.batch_calls.append(list(texts))
        return [list(self.vectors_by_text[t]) for t in texts]


class EmbedClassifyJobTests(unittest.TestCase):
    def test_embeds_queued_rows_and_classifies_without_concerns(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "10",
                    "title": "Fler cyklar",
                    "summary": "Bygg cykelväg",
                    "description": None,
                    "concerns": None,
                    "needs_embed": True,
                    "content_hash": "abc",
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        embedder = RecordingEmbedder({"Fler cyklar\nBygg cykelväg\n": [0.95, 0.05, 0.0]})

        result = run_embed_classify(
            proposals,
            amnen,
            embedder,
            threshold=0.5,
        )

        row = proposals.get("umea-2480", "10")
        self.assertEqual(row["embedding"], [0.95, 0.05, 0.0])
        self.assertEqual(row["amne"], "Trafik")
        self.assertFalse(row["needs_embed"])
        self.assertEqual(result.embedded, 1)
        self.assertEqual(result.classified, 1)

    def test_batches_via_embed_many_in_input_order(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "1",
                    "title": "A",
                    "summary": "Ett",
                    "description": None,
                    "concerns": None,
                    "needs_embed": True,
                },
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "2",
                    "title": "B",
                    "summary": "Två",
                    "description": None,
                    "concerns": None,
                    "needs_embed": True,
                },
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        embedder = BatchRecordingEmbedder(
            {
                "A\nEtt\n": [0.95, 0.05, 0.0],
                "B\nTvå\n": [0.9, 0.1, 0.0],
            }
        )

        result = run_embed_classify(
            proposals, amnen, embedder, threshold=0.5, batch_size=10
        )

        self.assertEqual(embedder.batch_calls, [["A\nEtt\n", "B\nTvå\n"]])
        self.assertEqual(result.embedded, 2)
        self.assertEqual(proposals.get("umea-2480", "1")["embedding"], [0.95, 0.05, 0.0])
        self.assertEqual(proposals.get("umea-2480", "2")["embedding"], [0.9, 0.1, 0.0])
        self.assertEqual(proposals.get("umea-2480", "1")["amne"], "Trafik")
        self.assertEqual(proposals.get("umea-2480", "2")["amne"], "Trafik")

    def test_skips_gateway_when_queued_row_already_has_embedding(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "20",
                    "title": "Redan",
                    "summary": "Inbäddad",
                    "description": None,
                    "concerns": None,
                    "needs_embed": True,
                    "embedding": [0.95, 0.05, 0.0],
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        embedder = BatchRecordingEmbedder({})

        result = run_embed_classify(
            proposals, amnen, embedder, threshold=0.5, batch_size=10
        )

        self.assertEqual(embedder.batch_calls, [])
        self.assertEqual(result.embedded, 0)
        self.assertEqual(result.classified, 1)
        row = proposals.get("umea-2480", "20")
        self.assertEqual(row["embedding"], [0.95, 0.05, 0.0])
        self.assertEqual(row["amne"], "Trafik")
        self.assertFalse(row["needs_embed"])

    def test_reports_progress_for_embed_and_classify_phases(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "1",
                    "title": "A",
                    "summary": "Ett",
                    "description": None,
                    "concerns": None,
                    "needs_embed": True,
                },
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "2",
                    "title": "B",
                    "summary": "Två",
                    "description": None,
                    "concerns": None,
                    "needs_embed": True,
                },
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        embedder = BatchRecordingEmbedder(
            {
                "A\nEtt\n": [0.95, 0.05, 0.0],
                "B\nTvå\n": [0.9, 0.1, 0.0],
            }
        )
        events = []

        run_embed_classify(
            proposals,
            amnen,
            embedder,
            threshold=0.5,
            batch_size=1,
            on_progress=lambda done, total, phase: events.append((done, total, phase)),
        )

        self.assertEqual(
            events,
            [
                (1, 2, "embed"),
                (2, 2, "embed"),
                (1, 2, "classify"),
                (2, 2, "classify"),
            ],
        )

    def test_does_not_reclassify_when_usable_concerns(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "goteborg-1480",
                    "matter_id": "11",
                    "title": "Ny skola",
                    "summary": "Bygg skola",
                    "description": None,
                    "concerns": "Skola",
                    "amne": "Skola",
                    "needs_embed": True,
                    "content_hash": "def",
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [
                {"label": "Trafik", "prototype": [1.0, 0.0, 0.0]},
                {"label": "Skola", "prototype": [0.0, 1.0, 0.0]},
            ]
        )
        # Embedding nearer Trafik — must not override concerns-sourced Ämne.
        embedder = RecordingEmbedder({"Ny skola\nBygg skola\n": [1.0, 0.0, 0.0]})

        run_embed_classify(proposals, amnen, embedder, threshold=0.1)

        row = proposals.get("goteborg-1480", "11")
        self.assertEqual(row["amne"], "Skola")
        self.assertEqual(row["embedding"], [1.0, 0.0, 0.0])
        self.assertFalse(row["needs_embed"])

    def test_non_gbg_with_concerns_still_classifies(self):
        """Only Göteborg Gäller skips classify — other kommuner still cosine-assign."""
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "11b",
                    "title": "Ny skola",
                    "summary": "Bygg skola",
                    "description": None,
                    "concerns": "Skola",
                    "amne": None,
                    "needs_embed": True,
                    "content_hash": "def2",
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        embedder = RecordingEmbedder({"Ny skola\nBygg skola\n": [0.95, 0.05, 0.0]})

        result = run_embed_classify(proposals, amnen, embedder, threshold=0.5)

        row = proposals.get("umea-2480", "11b")
        self.assertEqual(row["amne"], "Trafik")
        self.assertFalse(row["needs_embed"])
        self.assertEqual(result.classified, 1)

    def test_weak_match_leaves_amne_null(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "12",
                    "title": "Okänt",
                    "summary": "Vagt",
                    "description": None,
                    "concerns": None,
                    "needs_embed": True,
                    "content_hash": "ghi",
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        embedder = RecordingEmbedder({"Okänt\nVagt\n": [0.0, 0.0, 1.0]})

        run_embed_classify(proposals, amnen, embedder, threshold=0.8)

        row = proposals.get("umea-2480", "12")
        self.assertIsNone(row.get("amne"))
        self.assertFalse(row["needs_embed"])

    def test_builds_prototype_for_promoted_label_from_gbg_exemplars(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "goteborg-1480",
                    "matter_id": "13",
                    "title": "Cykel",
                    "summary": "Bana",
                    "description": None,
                    "concerns": "Trafik",
                    "amne": "Trafik",
                    "needs_embed": True,
                    "content_hash": "jkl",
                }
            ]
        )
        amnen = MemoryAmnenStore([{"label": "Trafik", "prototype": None}])
        embedder = RecordingEmbedder({"Cykel\nBana\n": [1.0, 0.0, 0.0]})

        result = run_embed_classify(proposals, amnen, embedder, threshold=0.5)

        self.assertEqual(result.prototypes_updated, 1)
        self.assertEqual(amnen.get("Trafik")["prototype"], [1.0, 0.0, 0.0])


class SyncDoesNotRequireClassifyTests(unittest.TestCase):
    def test_prepare_sync_row_sets_amne_without_embedder(self):
        """Upsert path mirrors Gäller and queues embed; classify stays out of band."""
        row = prepare_sync_row(
            {
                "matter_id": "20",
                "title": "Fler bänkar",
                "summary": "I parken",
                "description": None,
                "concerns": "Park",
            },
            existing=None,
            mirror_concerns=True,
        )
        proposals = MemoryProposalsStore()
        sync_municipality_direct(
            proposals,
            municipality_safe_name="goteborg-1480",
            rows=[row],
            active_matter_ids={"20"},
            archived_matter_ids=set(),
            orphan_stamp_allowed=True,
        )
        stored = proposals.get("goteborg-1480", "20")
        self.assertEqual(stored["amne"], "Park")
        self.assertTrue(stored["needs_embed"])
        self.assertNotIn("embedding", stored)


class GatewayEmbedderTests(unittest.TestCase):
    def test_requires_ai_gateway_api_key(self):
        from src.embedder import GatewayEmbedder

        with self.assertRaisesRegex(ValueError, "AI_GATEWAY_API_KEY"):
            GatewayEmbedder("")

    def test_posts_to_vercel_gateway_with_openai_model(self):
        from unittest.mock import MagicMock, patch

        from src.embedder import DEFAULT_EMBEDDING_MODEL, GatewayEmbedder

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"data": [{"embedding": [0.1, 0.2, 0.3]}]}

        with patch("src.embedder.requests.post", return_value=mock_resp) as post:
            embedder = GatewayEmbedder("test-key")
            vector = embedder.embed("Fler cykelbanor")

        self.assertEqual(vector, [0.1, 0.2, 0.3])
        args, kwargs = post.call_args
        self.assertEqual(args[0], "https://ai-gateway.vercel.sh/v1/embeddings")
        self.assertEqual(kwargs["json"]["model"], DEFAULT_EMBEDDING_MODEL)
        self.assertEqual(kwargs["json"]["input"], ["Fler cykelbanor"])
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-key")

    def test_embed_many_posts_batch_and_returns_vectors_in_input_order(self):
        from unittest.mock import MagicMock, patch

        from src.embedder import DEFAULT_EMBEDDING_MODEL, GatewayEmbedder

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        # API may return items out of order; index field is the authority.
        mock_resp.json.return_value = {
            "data": [
                {"index": 1, "embedding": [0.0, 1.0]},
                {"index": 0, "embedding": [1.0, 0.0]},
            ]
        }

        with patch("src.embedder.requests.post", return_value=mock_resp) as post:
            embedder = GatewayEmbedder("test-key")
            vectors = embedder.embed_many(["första", "andra"])

        self.assertEqual(vectors, [[1.0, 0.0], [0.0, 1.0]])
        args, kwargs = post.call_args
        self.assertEqual(args[0], "https://ai-gateway.vercel.sh/v1/embeddings")
        self.assertEqual(kwargs["json"]["model"], DEFAULT_EMBEDDING_MODEL)
        self.assertEqual(kwargs["json"]["input"], ["första", "andra"])
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-key")

    def test_embed_many_rejects_incomplete_indexes(self):
        from unittest.mock import MagicMock, patch

        from src.embedder import GatewayEmbedder

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "data": [
                {"index": 0, "embedding": [1.0, 0.0]},
                {"index": 0, "embedding": [0.0, 1.0]},
            ]
        }

        with patch("src.embedder.requests.post", return_value=mock_resp):
            embedder = GatewayEmbedder("test-key")
            with self.assertRaisesRegex(RuntimeError, "Duplicate embedding index|incomplete"):
                embedder.embed_many(["första", "andra"])

    def test_embed_many_rejects_count_mismatch(self):
        from unittest.mock import MagicMock, patch

        from src.embedder import GatewayEmbedder

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "data": [{"index": 0, "embedding": [1.0, 0.0]}]
        }

        with patch("src.embedder.requests.post", return_value=mock_resp):
            embedder = GatewayEmbedder("test-key")
            with self.assertRaisesRegex(RuntimeError, "count mismatch"):
                embedder.embed_many(["första", "andra"])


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
