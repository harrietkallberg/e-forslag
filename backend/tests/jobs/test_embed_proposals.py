"""The embed pass: what it sends, what it writes, and what it refuses to write.

`needs_embed` is the only thing that brings a Förslag back here, and the sync
only sets it when the source text moves (ADR 0017). So a row this pass drops on
the floor is not retried tomorrow — it is stranded until somebody edits the
Förslag upstream. That asymmetry is why the interesting cases below are all
failure cases: a row left queued is recoverable, a row marked done wrongly is
not.
"""

from __future__ import annotations

import unittest

from etl.load.proposals_store import MemoryProposalsStore
from jobs.embed_proposals import run_embed_pass

MUNICIPALITY = "falun-2080"


def _row(matter_id, *, needs_embed=True, title="Ett förslag", summary="Kort", description="Lång text"):
    return {
        "municipality_safe_name": MUNICIPALITY,
        "matter_id": matter_id,
        "title": title,
        "summary": summary,
        "description": description,
        "needs_embed": needs_embed,
        "embedding": None,
    }


class RecordingEmbedder:
    """Returns one distinct vector per text, and remembers what it was asked."""

    def __init__(self):
        self.batches: list[list[str]] = []

    def embed_many(self, texts):
        self.batches.append(list(texts))
        return [[float(len(self.batches)), float(i)] for i, _ in enumerate(texts)]

    @property
    def texts(self):
        return [text for batch in self.batches for text in batch]


class ShortEmbedder:
    """A provider that drops one vector from the batch it was given."""

    def embed_many(self, texts):
        return [[0.1, 0.2] for _ in list(texts)[:-1]]


class EmptyVectorEmbedder:
    def embed_many(self, texts):
        return [[] for _ in texts]


class ExplodingEmbedder:
    def embed_many(self, texts):
        raise RuntimeError("gateway is down")


class WhatGetsEmbedded(unittest.TestCase):
    def test_only_queued_rows_are_sent(self):
        store = MemoryProposalsStore([_row("a"), _row("b", needs_embed=False)])
        embedder = RecordingEmbedder()

        result = run_embed_pass(store, embedder)

        self.assertEqual(result.embedded, 1)
        self.assertEqual(len(embedder.texts), 1)
        self.assertEqual(store.get(MUNICIPALITY, "b")["embedding"], None)

    def test_the_embedded_text_is_title_summary_description(self):
        store = MemoryProposalsStore(
            [_row("a", title="Rubrik", summary="Sammanfattning", description="Brödtext")]
        )
        embedder = RecordingEmbedder()

        run_embed_pass(store, embedder)

        self.assertEqual(embedder.texts, ["Rubrik\nSammanfattning\nBrödtext"])

    def test_a_successful_write_stores_the_vector_and_clears_the_flag(self):
        store = MemoryProposalsStore([_row("a")])

        run_embed_pass(store, RecordingEmbedder())

        saved = store.get(MUNICIPALITY, "a")
        self.assertEqual(saved["embedding"], [1.0, 0.0])
        self.assertFalse(saved["needs_embed"])

    def test_batches_respect_batch_size(self):
        store = MemoryProposalsStore([_row(str(n)) for n in range(5)])
        embedder = RecordingEmbedder()

        result = run_embed_pass(store, embedder, batch_size=2)

        self.assertEqual(result.embedded, 5)
        self.assertEqual([len(batch) for batch in embedder.batches], [2, 2, 1])

    def test_progress_is_reported_per_batch_and_never_overruns_the_total(self):
        store = MemoryProposalsStore([_row(str(n)) for n in range(5)])
        seen = []

        run_embed_pass(
            store,
            RecordingEmbedder(),
            batch_size=2,
            on_progress=lambda done, total: seen.append((done, total)),
        )

        self.assertEqual(seen, [(2, 5), (4, 5), (5, 5)])


class WhatStaysQueued(unittest.TestCase):
    def test_a_textless_row_is_not_sent_and_keeps_its_flag(self):
        store = MemoryProposalsStore(
            [_row("empty", title=None, summary=None, description=None)]
        )
        embedder = RecordingEmbedder()

        result = run_embed_pass(store, embedder)

        self.assertEqual(result.embedded, 0)
        self.assertEqual(result.skipped_without_text, 1)
        self.assertEqual(embedder.batches, [])
        # Left queued on purpose: no text usually means the detail page has not
        # been read yet (ADR 0016), which is temporary.
        self.assertTrue(store.get(MUNICIPALITY, "empty")["needs_embed"])

    def test_whitespace_only_text_counts_as_no_text(self):
        store = MemoryProposalsStore(
            [_row("blank", title="   ", summary="", description="\n")]
        )

        result = run_embed_pass(store, RecordingEmbedder())

        self.assertEqual(result.skipped_without_text, 1)
        self.assertTrue(store.get(MUNICIPALITY, "blank")["needs_embed"])

    def test_an_empty_vector_is_not_written_and_the_row_stays_queued(self):
        # Writing it would clear needs_embed, and nothing recomputes until the
        # source text moves — so the Förslag would be stranded with no vector.
        store = MemoryProposalsStore([_row("a")])

        result = run_embed_pass(store, EmptyVectorEmbedder())

        saved = store.get(MUNICIPALITY, "a")
        self.assertEqual(result.embedded, 0)
        self.assertIsNone(saved["embedding"])
        self.assertTrue(saved["needs_embed"])

    def test_a_provider_failure_leaves_every_row_queued(self):
        store = MemoryProposalsStore([_row("a"), _row("b")])

        with self.assertRaises(RuntimeError):
            run_embed_pass(store, ExplodingEmbedder())

        for matter_id in ("a", "b"):
            saved = store.get(MUNICIPALITY, matter_id)
            self.assertTrue(saved["needs_embed"], matter_id)
            self.assertIsNone(saved["embedding"], matter_id)

    def test_an_earlier_batchs_writes_survive_a_later_batchs_failure(self):
        """Partial progress is the point of batching — it must not roll back."""

        class FailsOnSecondBatch:
            def __init__(self):
                self.calls = 0

            def embed_many(self, texts):
                self.calls += 1
                if self.calls > 1:
                    raise RuntimeError("gateway is down")
                return [[0.5, 0.5] for _ in texts]

        store = MemoryProposalsStore([_row("a"), _row("b")])

        with self.assertRaises(RuntimeError):
            run_embed_pass(store, FailsOnSecondBatch(), batch_size=1)

        self.assertFalse(store.get(MUNICIPALITY, "a")["needs_embed"])
        self.assertTrue(store.get(MUNICIPALITY, "b")["needs_embed"])


class AMisalignedBatchIsRefused(unittest.TestCase):
    """A batch is positional: vector *i* belongs to row *i*.

    A provider returning a different count has dropped or added one somewhere,
    and every vector past that point may belong to a different Förslag. `zip`
    would truncate silently and write the misalignment — a wrong vector on a
    row whose `needs_embed` is then cleared, which nothing ever revisits.
    """

    def test_a_short_batch_raises_rather_than_writing_any_of_it(self):
        store = MemoryProposalsStore([_row("a"), _row("b"), _row("c")])

        with self.assertRaises(RuntimeError) as caught:
            run_embed_pass(store, ShortEmbedder(), batch_size=3)

        self.assertIn("refusing", str(caught.exception).lower())
        for matter_id in ("a", "b", "c"):
            saved = store.get(MUNICIPALITY, matter_id)
            self.assertTrue(saved["needs_embed"], matter_id)
            self.assertIsNone(saved["embedding"], matter_id)


if __name__ == "__main__":
    unittest.main()
