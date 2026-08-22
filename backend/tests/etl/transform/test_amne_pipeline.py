"""Staged Ämne pipeline: summarize → embed → classify, plus shadow."""

import unittest

from etl.load.amnen_store import MemoryAmnenStore
from etl.load.proposals_store import MemoryProposalsStore
from etl.load.shadow_evaluations_store import MemoryShadowEvaluationStore
from etl.transform.amne import (
    CURRENT_SUMMARY_VERSION,
    SummaryResult,
    proposal_embed_text,
    run_amne_pipeline,
)


class FixedSummarizer:
    def __init__(self, result, *, error=None):
        self.result = result
        self.error = error
        self.calls = []

    def summarize(self, *, title, description):
        self.calls.append({"title": title, "description": description})
        if self.error is not None:
            raise self.error
        return self.result


class SequenceSummarizer:
    """Returns successive results/errors, then repeats the last outcome."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def summarize(self, *, title, description):
        self.calls.append({"title": title, "description": description})
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class RecordingEmbedder:
    def __init__(self, vectors_by_text):
        self.vectors_by_text = dict(vectors_by_text)
        self.calls = []

    def embed(self, text):
        self.calls.append(text)
        return list(self.vectors_by_text[text])


def _complete_summaries():
    return SummaryResult(
        can_summarize=True,
        classification_summary="Bygg en cykelväg längs älven i Umeå.",
        public_summary="Bygg en cykelväg längs älven så fler kan cykla tryggt till jobbet.",
        summary_status_reason=None,
    )


class AmnePipelineTests(unittest.TestCase):
    def test_non_goteborg_persists_both_summaries_then_embeds_classification_text(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "10",
                    "title": "Fler cyklar",
                    "description": "Bygg cykelväg längs älven så folk kan cykla till jobbet.",
                    "summary": "Lång källa",
                    "concerns": None,
                    "amne": "Park",
                    "summary_status": "pending",
                    "summary_attempts": 0,
                    "voting_active": False,
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        expected_text = proposal_embed_text(
            title="Fler cyklar",
            classification_summary="Bygg en cykelväg längs älven i Umeå.",
            municipality_safe_name="umea-2480",
        )
        embedder = RecordingEmbedder({expected_text: [0.95, 0.05, 0.0]})
        summarizer = FixedSummarizer(_complete_summaries())

        result = run_amne_pipeline(
            proposals,
            amnen,
            embedder,
            summarizer=summarizer,
            threshold=0.5,
        )

        row = proposals.get("umea-2480", "10")
        self.assertEqual(summarizer.calls[0]["title"], "Fler cyklar")
        self.assertEqual(
            summarizer.calls[0]["description"],
            "Bygg cykelväg längs älven så folk kan cykla till jobbet.",
        )
        self.assertEqual(
            row["classification_summary"],
            "Bygg en cykelväg längs älven i Umeå.",
        )
        self.assertEqual(
            row["public_summary"],
            "Bygg en cykelväg längs älven så fler kan cykla tryggt till jobbet.",
        )
        self.assertEqual(row["summary_status"], "complete")
        self.assertEqual(row["summary_version"], CURRENT_SUMMARY_VERSION)
        self.assertEqual(row["embedding"], [0.95, 0.05, 0.0])
        self.assertEqual(row["amne"], "Trafik")
        self.assertFalse(row["needs_embed"])
        self.assertEqual(embedder.calls, [expected_text])
        self.assertEqual(result.summarized, 1)
        self.assertEqual(result.embedded, 1)
        self.assertEqual(result.classified, 1)

    def test_successful_summary_reembeds_instead_of_reusing_old_vector(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "10b",
                    "title": "Fler cyklar",
                    "description": "Bygg cykelväg längs älven så folk kan cykla till jobbet.",
                    "amne": "Park",
                    "summary_status": "pending",
                    "summary_attempts": 0,
                    "embedding": [0.0, 1.0, 0.0],
                    "needs_embed": False,
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        expected_text = proposal_embed_text(
            title="Fler cyklar",
            classification_summary="Bygg en cykelväg längs älven i Umeå.",
            municipality_safe_name="umea-2480",
        )
        embedder = RecordingEmbedder({expected_text: [0.95, 0.05, 0.0]})

        run_amne_pipeline(
            proposals,
            amnen,
            embedder,
            summarizer=FixedSummarizer(_complete_summaries()),
            threshold=0.5,
        )

        row = proposals.get("umea-2480", "10b")
        self.assertEqual(embedder.calls, [expected_text])
        self.assertEqual(row["embedding"], [0.95, 0.05, 0.0])
        self.assertEqual(row["amne"], "Trafik")

    def test_unsummarizable_clears_old_amne_and_does_not_embed(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "11",
                    "title": "Hmm",
                    "description": "Bare åsikter utan åtgärd.",
                    "amne": "Trafik",
                    "summary_status": "pending",
                    "summary_attempts": 0,
                    "embedding": [0.1, 0.2],
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        embedder = RecordingEmbedder({})
        summarizer = FixedSummarizer(
            SummaryResult(
                can_summarize=False,
                classification_summary=None,
                public_summary=None,
                summary_status_reason="no_concrete_proposal",
            )
        )

        run_amne_pipeline(
            proposals, amnen, embedder, summarizer=summarizer, threshold=0.5
        )

        row = proposals.get("umea-2480", "11")
        self.assertEqual(row["summary_status"], "unsummarizable")
        self.assertEqual(row["summary_status_reason"], "no_concrete_proposal")
        self.assertIsNone(row["classification_summary"])
        self.assertIsNone(row["public_summary"])
        self.assertIsNone(row["amne"])
        self.assertEqual(embedder.calls, [])

    def test_second_summarizer_failure_is_error_and_preserves_amne(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "12",
                    "title": "Fler cyklar",
                    "description": "Bygg cykelväg.",
                    "amne": "Park",
                    "summary_status": "pending",
                    "summary_attempts": 1,
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        embedder = RecordingEmbedder({})
        summarizer = FixedSummarizer(
            _complete_summaries(), error=RuntimeError("timeout")
        )

        run_amne_pipeline(
            proposals, amnen, embedder, summarizer=summarizer, threshold=0.5
        )

        row = proposals.get("umea-2480", "12")
        self.assertEqual(row["summary_status"], "error")
        self.assertEqual(row["amne"], "Park")
        self.assertEqual(row["summary_attempts"], 2)
        self.assertIsNone(row.get("classification_summary"))
        self.assertEqual(embedder.calls, [])

    def test_first_summarizer_failure_stays_pending_for_retry(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "12b",
                    "title": "Fler cyklar",
                    "description": "Bygg cykelväg.",
                    "amne": "Park",
                    "summary_status": "pending",
                    "summary_attempts": 0,
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        embedder = RecordingEmbedder({})
        summarizer = FixedSummarizer(
            _complete_summaries(), error=RuntimeError("rate limit")
        )

        run_amne_pipeline(
            proposals, amnen, embedder, summarizer=summarizer, threshold=0.5
        )

        row = proposals.get("umea-2480", "12b")
        self.assertEqual(row["summary_status"], "pending")
        self.assertEqual(row["summary_attempts"], 1)
        self.assertEqual(row["amne"], "Park")

    def test_goteborg_does_not_call_summarizer_and_keeps_source_embed_text(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "goteborg-1480",
                    "matter_id": "13",
                    "title": "Ny skola",
                    "summary": "Bygg skola",
                    "description": None,
                    "concerns": "Skola",
                    "amne": "Skola",
                    "needs_embed": True,
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Skola", "prototype": [0.0, 1.0, 0.0]}]
        )
        expected_text = proposal_embed_text(
            title="Ny skola",
            summary="Bygg skola",
            description=None,
            municipality_safe_name="goteborg-1480",
        )
        embedder = RecordingEmbedder({expected_text: [0.0, 1.0, 0.0]})
        summarizer = FixedSummarizer(_complete_summaries())

        run_amne_pipeline(
            proposals, amnen, embedder, summarizer=summarizer, threshold=0.1
        )

        self.assertEqual(summarizer.calls, [])
        row = proposals.get("goteborg-1480", "13")
        self.assertEqual(row["amne"], "Skola")
        self.assertEqual(row["embedding"], [0.0, 1.0, 0.0])
        self.assertNotIn("classification_summary", row)

    def test_shadow_mode_does_not_replace_production_amne(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "14",
                    "title": "Fler cyklar",
                    "description": "Bygg cykelväg längs älven.",
                    "amne": "Park",
                    "summary_status": "pending",
                    "summary_attempts": 0,
                    "embedding": [0.1, 0.2, 0.3],
                    "needs_embed": False,
                    "public_summary": None,
                    "classification_summary": None,
                }
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]
        )
        expected_text = proposal_embed_text(
            title="Fler cyklar",
            classification_summary="Bygg en cykelväg längs älven i Umeå.",
            municipality_safe_name="umea-2480",
        )
        embedder = RecordingEmbedder({expected_text: [0.95, 0.05, 0.0]})
        evaluations = MemoryShadowEvaluationStore()

        run_amne_pipeline(
            proposals,
            amnen,
            embedder,
            summarizer=FixedSummarizer(_complete_summaries()),
            threshold=0.5,
            shadow=True,
            evaluations=evaluations,
        )

        row = proposals.get("umea-2480", "14")
        self.assertEqual(row["amne"], "Park")
        self.assertEqual(row["summary_status"], "pending")
        self.assertIsNone(row["public_summary"])
        self.assertIsNone(row["classification_summary"])
        self.assertEqual(row["embedding"], [0.1, 0.2, 0.3])
        self.assertFalse(row["needs_embed"])
        stored = evaluations.list_all()
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["candidate_amne"], "Trafik")
        self.assertEqual(stored[0]["current_amne"], "Park")
        self.assertEqual(
            stored[0]["classification_summary"],
            "Bygg en cykelväg längs älven i Umeå.",
        )
        self.assertEqual(
            stored[0]["public_summary"],
            "Bygg en cykelväg längs älven så fler kan cykla tryggt till jobbet.",
        )
        self.assertGreater(stored[0]["cosine_score"], 0.5)

    def test_shadow_unsummarizable_does_not_clear_production_amne(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "15",
                    "title": "Hmm",
                    "description": "Ingen åtgärd.",
                    "amne": "Trafik",
                    "summary_status": "pending",
                    "summary_attempts": 0,
                }
            ]
        )
        evaluations = MemoryShadowEvaluationStore()
        run_amne_pipeline(
            proposals,
            MemoryAmnenStore([{"label": "Trafik", "prototype": [1.0, 0.0, 0.0]}]),
            RecordingEmbedder({}),
            summarizer=FixedSummarizer(
                SummaryResult(
                    can_summarize=False,
                    classification_summary=None,
                    public_summary=None,
                    summary_status_reason="insufficient_content",
                )
            ),
            shadow=True,
            evaluations=evaluations,
        )
        row = proposals.get("umea-2480", "15")
        self.assertEqual(row["amne"], "Trafik")
        self.assertEqual(row["summary_status"], "pending")
        self.assertIsNone(row.get("public_summary"))
        self.assertIsNone(row.get("classification_summary"))
        self.assertEqual(evaluations.list_all()[0]["summary_status"], "unsummarizable")

    def test_rebuilds_existing_goteborg_prototypes_from_exemplars(self):
        proposals = MemoryProposalsStore(
            [
                {
                    "municipality_safe_name": "goteborg-1480",
                    "matter_id": "g1",
                    "title": "Cykel",
                    "summary": "Bana",
                    "description": None,
                    "concerns": "Trafik",
                    "amne": "Trafik",
                    "embedding": [1.0, 0.0, 0.0],
                    "needs_embed": False,
                },
                {
                    "municipality_safe_name": "umea-2480",
                    "matter_id": "16",
                    "title": "Fler cyklar",
                    "description": "Bygg cykelväg.",
                    "summary_status": "complete",
                    "classification_summary": "Bygg en cykelväg längs älven i Umeå.",
                    "public_summary": "Bygg en cykelväg längs älven.",
                    "summary_version": CURRENT_SUMMARY_VERSION,
                    "needs_embed": True,
                },
            ]
        )
        amnen = MemoryAmnenStore(
            [{"label": "Trafik", "prototype": [0.0, 1.0, 0.0]}]
        )
        expected_text = proposal_embed_text(
            title="Fler cyklar",
            classification_summary="Bygg en cykelväg längs älven i Umeå.",
            municipality_safe_name="umea-2480",
        )
        embedder = RecordingEmbedder({expected_text: [0.95, 0.05, 0.0]})

        run_amne_pipeline(
            proposals,
            amnen,
            embedder,
            summarizer=FixedSummarizer(_complete_summaries()),
            threshold=0.5,
            exemplar_rows=proposals.list_gbg_exemplars(),
        )

        self.assertEqual(amnen.get("Trafik")["prototype"], [1.0, 0.0, 0.0])
        self.assertEqual(proposals.get("umea-2480", "16")["amne"], "Trafik")


if __name__ == "__main__":
    unittest.main()
