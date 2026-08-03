"""Ämne pipeline seams: GBG copy/promote, skip-unchanged, classify (#38)."""

import unittest

from src.amne import (
    MemoryAmnenStore,
    classify_amne,
    collect_promotions,
    prepare_sync_row,
    promote_amne_label,
    run_embed_classify,
)
from src.reconcile import MemoryProposalsStore, sync_municipality_direct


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


class RecordingEmbedder:
    def __init__(self, vectors_by_text):
        self.vectors_by_text = dict(vectors_by_text)
        self.calls = []

    def embed(self, text):
        self.calls.append(text)
        return list(self.vectors_by_text[text])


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
        self.assertEqual(kwargs["json"]["input"], "Fler cykelbanor")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-key")
