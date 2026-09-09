"""Ämne pipeline seams: GBG copy/promote, skip-unchanged, classify (#38)."""

import unittest

from goteborg_galler_vocabulary import (
    VOCABULARY_PATH,
    goteborg_galler_labels,
    residual_labels,
)

from etl.load.amnen_store import MemoryAmnenStore
from etl.load.proposals_store import MemoryProposalsStore
from etl.load.reconcile import sync_municipality_direct
from etl.transform.amne import (
    COSINE_EXCLUDED_AMNEN,
    CURRENT_SUMMARY_VERSION,
    RESIDUAL_AMNE,
    classify_amne,
    collect_promotions,
    is_goteborg_municipality,
    prepare_sync_row,
    promote_amne_label,
    proposal_summary_source_hash,
    run_embed_classify,
)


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

    def test_gbg_mirror_queues_classify_from_presence_flag_without_vector(self):
        incoming = {
            "matter_id": "2c",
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
                "has_embedding": True,
                "needs_embed": False,
            },
            mirror_concerns=True,
        )
        self.assertIsNone(row["amne"])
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
                "municipality_safe_name": "goteborg-1480",
                "matter_id": "3",
                "title": "Fler bänkar",
                "summary": "Sätt ut bänkar",
                "description": None,
                "concerns": "Park",
            },
            existing=None,
            mirror_concerns=True,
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
                "municipality_safe_name": "goteborg-1480",
                "matter_id": "5",
                "title": "Gammal titel",
                "summary": "Gammal text",
                "description": None,
                "concerns": "Park",
            },
            existing=None,
            mirror_concerns=True,
        )["content_hash"]
        row = prepare_sync_row(
            {
                "municipality_safe_name": "goteborg-1480",
                "matter_id": "5",
                "title": "Ny titel",
                "summary": "Ny text",
                "description": None,
                "concerns": "Park",
            },
            existing={"content_hash": existing_hash, "embedding": [0.1], "needs_embed": False},
            mirror_concerns=True,
        )
        self.assertTrue(row["needs_embed"])
        self.assertNotEqual(row["content_hash"], existing_hash)

    def test_missing_embedding_marks_needs_embed_even_if_hash_matches(self):
        hashed = prepare_sync_row(
            {
                "municipality_safe_name": "goteborg-1480",
                "matter_id": "6",
                "title": "Stabil titel",
                "summary": "Stabil text",
                "description": None,
                "concerns": "Park",
            },
            existing=None,
            mirror_concerns=True,
        )
        row = prepare_sync_row(
            {
                "municipality_safe_name": "goteborg-1480",
                "matter_id": "6",
                "title": "Stabil titel",
                "summary": "Stabil text",
                "description": None,
                "concerns": "Park",
            },
            existing={"content_hash": hashed["content_hash"], "embedding": None, "needs_embed": False},
            mirror_concerns=True,
        )
        self.assertTrue(row["needs_embed"])

    def test_unchanged_text_preserves_pending_needs_embed(self):
        """Second sync must not clear a queue flag the embed job has not finished."""
        incoming = {
            "municipality_safe_name": "goteborg-1480",
            "matter_id": "6b",
            "title": "Fler bänkar",
            "summary": "Sätt ut bänkar",
            "description": None,
            "concerns": None,
        }
        first = prepare_sync_row(incoming, existing=None, mirror_concerns=True)
        second = prepare_sync_row(
            incoming,
            existing={
                "content_hash": first["content_hash"],
                "embedding": [0.1, 0.2],
                "needs_embed": True,
            },
            mirror_concerns=True,
        )
        self.assertTrue(second["needs_embed"])

    def test_has_embedding_flag_skips_reembed_without_vector(self):
        incoming = {
            "municipality_safe_name": "goteborg-1480",
            "matter_id": "6c",
            "title": "Fler bänkar",
            "summary": "Sätt ut bänkar",
            "description": None,
            "concerns": "Park",
        }
        content_hash = prepare_sync_row(
            incoming, existing=None, mirror_concerns=True
        )["content_hash"]
        row = prepare_sync_row(
            incoming,
            existing={
                "content_hash": content_hash,
                "has_embedding": True,
                "needs_embed": False,
            },
            mirror_concerns=True,
        )
        self.assertFalse(row["needs_embed"])

    def test_has_embedding_false_queues_embed_even_if_hash_matches(self):
        incoming = {
            "municipality_safe_name": "goteborg-1480",
            "matter_id": "6d",
            "title": "Stabil titel",
            "summary": "Stabil text",
            "description": None,
            "concerns": None,
        }
        content_hash = prepare_sync_row(
            incoming, existing=None, mirror_concerns=True
        )["content_hash"]
        row = prepare_sync_row(
            incoming,
            existing={
                "content_hash": content_hash,
                "has_embedding": False,
                "needs_embed": False,
            },
            mirror_concerns=True,
        )
        self.assertTrue(row["needs_embed"])

    def test_sync_state_presence_is_enough_to_skip_reembed(self):
        incoming = {
            "municipality_safe_name": "goteborg-1480",
            "matter_id": "6e",
            "title": "Fler bänkar",
            "summary": "Sätt ut bänkar",
            "description": None,
            "concerns": "Park",
        }
        content_hash = prepare_sync_row(
            incoming, existing=None, mirror_concerns=True
        )["content_hash"]
        store = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "goteborg-1480",
                    "matter_id": "6e",
                    "content_hash": content_hash,
                    "embedding": [0.1, 0.2],
                    "needs_embed": False,
                }
            ]
        )
        state = store.list_amne_sync_state("goteborg-1480")
        self.assertNotIn("embedding", state[0])
        row = prepare_sync_row(incoming, existing=state[0], mirror_concerns=True)
        self.assertFalse(row["needs_embed"])


class PrepareSyncRowSummaryQueueTests(unittest.TestCase):
    def test_summary_source_hash_covers_title_and_description_only(self):
        hashed = proposal_summary_source_hash(
            title="Fler bänkar",
            description="Sätt ut bänkar i parken",
        )
        self.assertEqual(
            hashed,
            proposal_summary_source_hash(
                title="Fler bänkar",
                description="Sätt ut bänkar i parken",
            ),
        )
        self.assertNotEqual(
            hashed,
            proposal_summary_source_hash(
                title="Färre bänkar",
                description="Sätt ut bänkar i parken",
            ),
        )
        self.assertNotEqual(
            hashed,
            proposal_summary_source_hash(
                title="Fler bänkar",
                description="Sätt ut bänkar vid ån",
            ),
        )

    def test_non_goteborg_new_row_is_queued_for_summary_not_embed_fallback(self):
        row = prepare_sync_row(
            {
                "municipality_safe_name": "umea-2480",
                "matter_id": "s1",
                "title": "Fler bänkar",
                "summary": "Kommunens korta text",
                "description": "Sätt ut bänkar i parken",
                "concerns": None,
            },
            existing=None,
        )
        self.assertEqual(row["summary_status"], "pending")
        self.assertEqual(row["summary_attempts"], 0)
        self.assertEqual(row["summary_version"], CURRENT_SUMMARY_VERSION)
        self.assertEqual(
            row["summary_source_hash"],
            proposal_summary_source_hash(
                title="Fler bänkar",
                description="Sätt ut bänkar i parken",
            ),
        )
        self.assertFalse(row["needs_embed"])

    def test_goteborg_is_not_queued_for_llm_summary(self):
        row = prepare_sync_row(
            {
                "municipality_safe_name": "goteborg-1480",
                "matter_id": "s2",
                "title": "Fler cykelbanor",
                "summary": "Bygg ut cykelvägar",
                "description": None,
                "concerns": "Trafik",
            },
            existing=None,
            mirror_concerns=True,
        )
        self.assertNotEqual(row.get("summary_status"), "pending")
        self.assertTrue(row["needs_embed"])

    def test_title_or_description_change_requeues_summary_and_resets_attempts(self):
        incoming = {
            "municipality_safe_name": "umea-2480",
            "matter_id": "s3",
            "title": "Ny titel",
            "summary": "irrelevant",
            "description": "Ny beskrivning",
            "concerns": None,
        }
        row = prepare_sync_row(
            incoming,
            existing={
                "summary_status": "complete",
                "summary_version": CURRENT_SUMMARY_VERSION,
                "summary_source_hash": proposal_summary_source_hash(
                    title="Gammal titel",
                    description="Gammal beskrivning",
                ),
                "summary_attempts": 2,
                "amne": "Trafik",
                "has_embedding": True,
                "needs_embed": False,
                "classification_summary": "Gammal klassificeringssammanfattning",
                "public_summary": "Gammal besökarsammanfattning",
                "summary_status_reason": None,
            },
        )
        self.assertEqual(row["summary_status"], "pending")
        self.assertEqual(row["summary_attempts"], 0)
        self.assertFalse(row["needs_embed"])
        self.assertIsNone(row["classification_summary"])
        self.assertIsNone(row["public_summary"])
        self.assertIsNone(row["summary_status_reason"])
        self.assertNotIn("amne", row)

    def test_stale_summary_version_requeues_even_when_source_is_unchanged(self):
        incoming = {
            "municipality_safe_name": "falun-2080",
            "matter_id": "s4",
            "title": "Fler bänkar",
            "description": "Sätt ut bänkar",
        }
        source_hash = proposal_summary_source_hash(
            title="Fler bänkar", description="Sätt ut bänkar"
        )
        row = prepare_sync_row(
            incoming,
            existing={
                "summary_status": "complete",
                "summary_version": CURRENT_SUMMARY_VERSION - 1,
                "summary_source_hash": source_hash,
                "has_embedding": True,
                "needs_embed": False,
            },
        )
        self.assertEqual(row["summary_status"], "pending")
        self.assertEqual(row["summary_version"], CURRENT_SUMMARY_VERSION)
        self.assertIsNone(row["classification_summary"])
        self.assertIsNone(row["public_summary"])
        self.assertIsNone(row["summary_status_reason"])

    def test_complete_summary_with_current_version_is_not_requeued(self):
        incoming = {
            "municipality_safe_name": "falun-2080",
            "matter_id": "s5",
            "title": "Fler bänkar",
            "description": "Sätt ut bänkar",
        }
        source_hash = proposal_summary_source_hash(
            title="Fler bänkar", description="Sätt ut bänkar"
        )
        row = prepare_sync_row(
            incoming,
            existing={
                "summary_status": "complete",
                "summary_version": CURRENT_SUMMARY_VERSION,
                "summary_source_hash": source_hash,
                "has_embedding": True,
                "needs_embed": False,
            },
        )
        self.assertEqual(row["summary_status"], "complete")
        self.assertFalse(row["needs_embed"])

    def test_error_status_is_not_auto_requeued_until_source_changes(self):
        incoming = {
            "municipality_safe_name": "falun-2080",
            "matter_id": "s6",
            "title": "Fler bänkar",
            "description": "Sätt ut bänkar",
        }
        source_hash = proposal_summary_source_hash(
            title="Fler bänkar", description="Sätt ut bänkar"
        )
        row = prepare_sync_row(
            incoming,
            existing={
                "summary_status": "error",
                "summary_version": CURRENT_SUMMARY_VERSION,
                "summary_source_hash": source_hash,
                "summary_attempts": 2,
                "amne": "Park",
                "has_embedding": True,
                "needs_embed": False,
            },
        )
        self.assertEqual(row["summary_status"], "error")
        self.assertFalse(row["needs_embed"])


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

    def test_never_assigns_the_residual_amne_via_cosine(self):
        prototypes = {
            RESIDUAL_AMNE: [1.0, 0.0, 0.0],
            "Trafik": [0.0, 1.0, 0.0],
        }
        # Nearest overall is the residual label — must stay null, not junk drawer.
        self.assertIsNone(
            classify_amne([0.95, 0.05, 0.0], prototypes, threshold=0.5)
        )

    def test_assigns_specific_amne_when_the_residual_would_otherwise_win(self):
        prototypes = {
            RESIDUAL_AMNE: [1.0, 0.0, 0.0],
            "Trafik": [0.0, 1.0, 0.0],
        }
        self.assertEqual(
            classify_amne([0.05, 0.95, 0.0], prototypes, threshold=0.5),
            "Trafik",
        )


class ResidualAmneIsTheLabelGoteborgPublishesTests(unittest.TestCase):
    """The exclusion is a string match against data, so check it against the data.

    `COSINE_EXCLUDED_AMNEN` held `"Övrigt/annat"` while Göteborg publishes
    `"Övrigt/Annat"`, so the exclusion never fired and 300 non-Göteborg Förslag
    across 44 Kommuner were cosine-assigned the junk drawer ADR 0003 forbids.
    The old test passed only because it built its prototypes from the same typo,
    and the fix's first test passed because it hardcoded the corrected spelling
    — the same arrangement, one letter luckier.

    So the anchor is Göteborg's whole Gäller vocabulary, tracked as data in
    `tests/fixtures/goteborg_galler_vocabulary.json` and checked against the
    live corpus by `tests/etl/transform/test_amne_vocabulary.py`. This class
    runs in CI, where there is no corpus; it asserts that production's exclusion
    is exactly what the tracked vocabulary calls residual. See
    `tests/goteborg_galler_vocabulary.py` for why the two halves need each
    other.
    """

    def setUp(self):
        self.vocabulary = goteborg_galler_labels()
        self.residual = residual_labels()

    def test_the_exclusion_is_exactly_the_vocabularys_residual_labels(self):
        # Not "contains the one we know about": if Göteborg adds a second junk
        # drawer and somebody records it in the fixture without excluding it,
        # cosine would start assigning it. This is the assertion that says so.
        self.assertEqual(set(COSINE_EXCLUDED_AMNEN), self.residual)
        self.assertIn(RESIDUAL_AMNE, self.residual)

    def test_every_residual_label_is_one_the_vocabulary_actually_holds(self):
        # A residual label absent from the vocabulary is an exclusion that can
        # never fire — which is the shape the original bug had.
        self.assertTrue(self.residual)
        self.assertEqual(sorted(self.residual - self.vocabulary), [])

    def test_the_tracked_vocabulary_is_the_one_in_the_repo(self):
        # It is a committed file, not a snapshot someone regenerates locally;
        # the DB-backed test is what tells anyone it has gone stale.
        self.assertTrue(VOCABULARY_PATH.exists(), VOCABULARY_PATH)

    def test_cosine_skips_the_label_as_goteborg_spells_it(self):
        for label in sorted(self.residual):
            with self.subTest(label=label):
                prototypes = {label: [1.0, 0.0, 0.0], "Trafik": [0.0, 1.0, 0.0]}
                self.assertIsNone(
                    classify_amne([0.95, 0.05, 0.0], prototypes, threshold=0.5)
                )

    def test_a_non_residual_label_from_the_same_vocabulary_still_classifies(self):
        # The exclusion must take the junk drawer and nothing else with it.
        for label in sorted(self.vocabulary - self.residual):
            with self.subTest(label=label):
                prototypes = {label: [1.0, 0.0, 0.0], "Trafik": [0.0, 1.0, 0.0]}
                self.assertEqual(
                    classify_amne([0.95, 0.05, 0.0], prototypes, threshold=0.5),
                    label,
                )

    def test_a_casing_or_padding_drift_cannot_silently_reopen_the_junk_drawer(self):
        # What made the original bug invisible was that a near-miss spelling
        # simply stopped matching. Comparing normalized means the next drift
        # in how the label is written is inert rather than silent.
        for variant in (
            "Övrigt/annat",
            "ÖVRIGT/ANNAT",
            "övrigt/annat",
            " Övrigt/Annat ",
        ):
            with self.subTest(variant=variant):
                prototypes = {variant: [1.0, 0.0, 0.0], "Trafik": [0.0, 1.0, 0.0]}
                self.assertIsNone(
                    classify_amne([0.95, 0.05, 0.0], prototypes, threshold=0.5)
                )

    def test_a_different_amne_that_merely_starts_the_same_still_classifies(self):
        prototypes = {"Övriga vägar": [1.0, 0.0, 0.0], "Trafik": [0.0, 1.0, 0.0]}
        self.assertEqual(
            classify_amne([0.95, 0.05, 0.0], prototypes, threshold=0.5),
            "Övriga vägar",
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
                    "classification_summary": "Bygg cykelväg",
                    "summary_status": "complete",
                    "content_hash": "abc",
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        embedder = RecordingEmbedder({"Fler cyklar\nBygg cykelväg": [0.95, 0.05, 0.0]})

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
                    "concerns": "Park",
                    "needs_embed": True,
                    "classification_summary": "Ett",
                    "summary_status": "complete",
                },
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "2",
                    "title": "B",
                    "summary": "Två",
                    "description": None,
                    "concerns": "Park",
                    "needs_embed": True,
                    "classification_summary": "Två",
                    "summary_status": "complete",
                },
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        embedder = BatchRecordingEmbedder(
            {
                "A\nEtt": [0.95, 0.05, 0.0],
                "B\nTvå": [0.9, 0.1, 0.0],
            }
        )

        result = run_embed_classify(
            proposals, amnen, embedder, threshold=0.5, batch_size=10
        )

        self.assertEqual(embedder.batch_calls, [["A\nEtt", "B\nTvå"]])
        self.assertEqual(result.embedded, 2)
        self.assertEqual(proposals.get("umea-2480", "1")["embedding"], [0.95, 0.05, 0.0])
        self.assertEqual(proposals.get("umea-2480", "2")["embedding"], [0.9, 0.1, 0.0])
        self.assertEqual(proposals.get("umea-2480", "1")["amne"], "Trafik")
        self.assertEqual(proposals.get("umea-2480", "2")["amne"], "Trafik")

    def test_skips_gateway_when_queued_row_already_has_embedding(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "goteborg-1480",
                    "matter_id": "20",
                    "title": "Redan",
                    "summary": "Inbäddad",
                    "description": None,
                    "concerns": "Trafik",
                    "amne": "Trafik",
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
        row = proposals.get("goteborg-1480", "20")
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
                    "concerns": "Park",
                    "needs_embed": True,
                    "classification_summary": "Ett",
                    "summary_status": "complete",
                },
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "2",
                    "title": "B",
                    "summary": "Två",
                    "description": None,
                    "concerns": "Park",
                    "needs_embed": True,
                    "classification_summary": "Två",
                    "summary_status": "complete",
                },
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        embedder = BatchRecordingEmbedder(
            {
                "A\nEtt": [0.95, 0.05, 0.0],
                "B\nTvå": [0.9, 0.1, 0.0],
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
                    "classification_summary": "Bygg skola",
                    "summary_status": "complete",
                    "content_hash": "def2",
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        embedder = RecordingEmbedder({"Ny skola\nBygg skola": [0.95, 0.05, 0.0]})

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
                    "concerns": "Park",
                    "needs_embed": True,
                    "classification_summary": "Vagt",
                    "summary_status": "complete",
                    "content_hash": "ghi",
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        embedder = RecordingEmbedder({"Okänt\nVagt": [0.0, 0.0, 1.0]})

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
            orphan_fallback={"standardized_decision": "Ej längre listad"},
        )
        stored = proposals.get("goteborg-1480", "20")
        self.assertEqual(stored["amne"], "Park")
        self.assertTrue(stored["needs_embed"])
        self.assertNotIn("embedding", stored)


if __name__ == "__main__":
    unittest.main()