"""Ämne seams that survive ADR 0017: Göteborg's copy, promotion, the embed queue.

What used to live here as well — the cosine classifier, the generated-summary
queue, and the embed/classify job's own tests — went with the code they
described. The residual-label tests stayed and grew a job: the rule that
Övrigt/Annat is never an Ämne now guards the *mirroring* path rather than only
cosine assignment, because mirroring is the only way a label still reaches Ämne.
"""

import unittest

from goteborg_galler_vocabulary import (
    VOCABULARY_PATH,
    goteborg_galler_labels,
    residual_labels,
)

from etl.load.proposals_store import MemoryProposalsStore
from etl.load.reconcile import sync_municipality_direct
from etl.transform.amne import (
    RESIDUAL_AMNEN,
    amne_from_concerns,
    collect_promotions,
    is_goteborg_municipality,
    is_residual_amne,
    prepare_sync_row,
    promote_amne_label,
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
        # Was: queue classify, so cosine could assign one instead (ADR 0003).
        # Nothing classifies now (ADR 0017), and the text did not move, so
        # there is nothing to re-embed either. Ämne simply clears.
        self.assertFalse(row["needs_embed"])

    def test_a_residual_galler_label_is_not_mirrored_into_amne(self):
        # CONTEXT.md: a Förslag labelled Övrigt/Annat has no Ämne. This used to
        # be enforced only against cosine assignment, which left mirroring free
        # to write it — 155 Göteborg rows carry it in production today.
        row = prepare_sync_row(
            {
                "matter_id": "2c",
                "title": "Ny park",
                "summary": "Anlägg en park",
                "description": None,
                "concerns": "Övrigt/Annat",
            },
            existing=None,
            mirror_concerns=True,
        )
        self.assertIsNone(row["amne"])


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


class GoteborgMunicipalityIdentityTests(unittest.TestCase):
    def test_only_goteborg_1480_is_goteborg(self):
        self.assertTrue(is_goteborg_municipality("goteborg-1480"))
        self.assertFalse(is_goteborg_municipality("goteborg"))
        self.assertFalse(is_goteborg_municipality("nygoteborg-9999"))
        self.assertFalse(is_goteborg_municipality("umea-2480"))
        self.assertFalse(is_goteborg_municipality(None))


class ResidualAmneIsTheLabelGoteborgPublishesTests(unittest.TestCase):
    """The exclusion is a string match against data, so check it against the data.

    `RESIDUAL_AMNEN` (then `COSINE_EXCLUDED_AMNEN`) held `"Övrigt/annat"` while Göteborg publishes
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
        # mirroring would start writing it. This is the assertion that says so.
        self.assertEqual(set(RESIDUAL_AMNEN), self.residual)
        # Spelled out, so a rename of the constant cannot quietly empty the set.
        self.assertIn("Övrigt/Annat", self.residual)

    def test_every_residual_label_is_one_the_vocabulary_actually_holds(self):
        # A residual label absent from the vocabulary is an exclusion that can
        # never fire — which is the shape the original bug had.
        self.assertTrue(self.residual)
        self.assertEqual(sorted(self.residual - self.vocabulary), [])

    def test_the_tracked_vocabulary_is_the_one_in_the_repo(self):
        # It is a committed file, not a snapshot someone regenerates locally;
        # the DB-backed test is what tells anyone it has gone stale.
        self.assertTrue(VOCABULARY_PATH.exists(), VOCABULARY_PATH)

    def test_the_label_as_goteborg_spells_it_is_not_an_amne(self):
        for label in self.residual:
            with self.subTest(label=label):
                self.assertTrue(is_residual_amne(label))
                self.assertIsNone(amne_from_concerns(label))

    def test_a_non_residual_label_from_the_same_vocabulary_is_still_an_amne(self):
        ordinary = sorted(self.vocabulary - self.residual)
        self.assertTrue(ordinary, "vocabulary holds only residual labels")
        for label in ordinary[:5]:
            with self.subTest(label=label):
                self.assertFalse(is_residual_amne(label))
                self.assertEqual(amne_from_concerns(label), label)

    def test_a_casing_or_padding_drift_cannot_silently_reopen_the_junk_drawer(self):
        for label in self.residual:
            for drift in (label.lower(), label.upper(), f"  {label}  "):
                with self.subTest(drift=drift):
                    self.assertTrue(is_residual_amne(drift))
                    self.assertIsNone(amne_from_concerns(drift))

    def test_a_different_amne_that_merely_starts_the_same_is_unaffected(self):
        self.assertFalse(is_residual_amne("Övrigt/Annat men inte riktigt"))
        self.assertEqual(
            amne_from_concerns("Övrigt/Annat men inte riktigt"),
            "Övrigt/Annat men inte riktigt",
        )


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


if __name__ == "__main__":
    unittest.main()