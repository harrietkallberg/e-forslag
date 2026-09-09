"""Everything the Ämne job derives has to land on `proposal_enrichment`.

ADR 0008 moved derived data off `proposals` so that a full re-ingest cannot
damage it *by construction*. Phase 1b gave the job a store that routes each
field to its owner; what is not pinned anywhere is that the job's own write set
stays on the derived side of that line. A summary, a vector or an Ämne written
back onto `proposals` would be a source-owned column the sync is entitled to
overwrite, and the guarantee would be gone without anything failing.

Two checks, because they fail for different reasons: the first catches a new
field the job writes that no enrichment column owns, and runs in CI; the second
catches the split not holding through real SQL, and needs a dev branch.
"""

from __future__ import annotations

import unittest

from neon_test_schema import connect_to_temporary_schema, drop_schema, needs_database

from etl.load.amnen_store import MemoryAmnenStore, NeonAmnenStore
from etl.load.proposals_store import (
    ENRICHMENT_COLUMNS,
    MemoryProposalsStore,
    NeonProposalsStore,
    split_fields,
)
from etl.transform.amne import SummaryResult, run_amne_pipeline

CLASSIFICATION_SUMMARY = "Bygg en cykelväg längs älven."
PUBLIC_SUMMARY = "Bygg en cykelväg längs älven så fler kan cykla tryggt."
EMBED_TEXT = "Fler cyklar\n" + CLASSIFICATION_SUMMARY
TRAFIK_VECTOR = [1.0, 0.0, 0.0]


class FixedSummarizer:
    def summarize(self, *, title, description):
        return SummaryResult(
            can_summarize=True,
            classification_summary=CLASSIFICATION_SUMMARY,
            public_summary=PUBLIC_SUMMARY,
            summary_status_reason=None,
        )


class FixedEmbedder:
    def embed(self, text):
        return list(TRAFIK_VECTOR)


def queued_forslag() -> dict:
    return {
        "municipality_safe_name": "umea-2480",
        "matter_id": "10",
        "title": "Fler cyklar",
        "description": "Det behövs en cykelväg längs älven.",
        "summary": None,
        "concerns": None,
        "summary_status": "pending",
        "summary_attempts": 0,
        "needs_embed": False,
    }


class RecordingProposals:
    """A store that remembers every field name the job wrote through it."""

    def __init__(self, inner):
        self._inner = inner
        self.written_fields: set[str] = set()

    def list_needing_embed(self):
        return self._inner.list_needing_embed()

    def list_needing_summary(self):
        return self._inner.list_needing_summary()

    def list_gbg_exemplars(self, municipality_safe_name=None):
        return self._inner.list_gbg_exemplars(municipality_safe_name)

    def patch_matter(self, municipality_safe_name, matter_id, fields):
        self.written_fields.update(fields)
        self._inner.patch_matter(municipality_safe_name, matter_id, fields)


class JobWriteSetTests(unittest.TestCase):
    def test_every_field_the_job_writes_is_owned_by_proposal_enrichment(self):
        proposals = RecordingProposals(MemoryProposalsStore([queued_forslag()]))
        amnen = MemoryAmnenStore([{"label": "Trafik", "prototype": TRAFIK_VECTOR}])

        run_amne_pipeline(
            proposals,
            amnen,
            FixedEmbedder(),
            summarizer=FixedSummarizer(),
            threshold=0.5,
            exemplar_rows=[],
        )

        self.assertTrue(proposals.written_fields)
        source, enrichment = split_fields(
            {name: None for name in proposals.written_fields}
        )
        self.assertEqual(source, {})
        self.assertEqual(set(enrichment), proposals.written_fields)
        self.assertLessEqual(proposals.written_fields, ENRICHMENT_COLUMNS)


@needs_database
class NeonWritesLandOnEnrichmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn, cls.schema = connect_to_temporary_schema("phase4_amnejob")

    @classmethod
    def tearDownClass(cls):
        drop_schema(cls.conn, cls.schema)

    def setUp(self):
        with self.conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{self.schema}"')
            cur.execute("TRUNCATE municipalities CASCADE")
            cur.execute("TRUNCATE amnen CASCADE")
            cur.execute(
                "INSERT INTO municipalities (municipality_code, safe_name, proper_name,"
                " in_system) VALUES (2480, 'umea-2480', 'Umeå', true)"
            )

    def seed_forslag(self) -> None:
        row = queued_forslag()
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO proposals (municipality_safe_name, matter_id, title,"
                " description, voting_active) VALUES (%s, %s, %s, %s, false)",
                (
                    row["municipality_safe_name"],
                    row["matter_id"],
                    row["title"],
                    row["description"],
                ),
            )
            cur.execute(
                "INSERT INTO proposal_enrichment (municipality_safe_name, matter_id,"
                " summary_status, summary_attempts, needs_embed)"
                " VALUES (%s, %s, 'pending', 0, false)",
                (row["municipality_safe_name"], row["matter_id"]),
            )

    def proposals_row(self) -> dict:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM proposals")
            return dict(cur.fetchone())

    def enrichment_row(self) -> dict:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM proposal_enrichment")
            return dict(cur.fetchone())

    def test_the_job_fills_enrichment_and_leaves_the_forslag_untouched(self):
        self.seed_forslag()
        before = self.proposals_row()
        proposals = NeonProposalsStore(self.conn)
        amnen = NeonAmnenStore(self.conn)
        amnen.upsert_label("Trafik", prototype=TRAFIK_VECTOR)

        result = run_amne_pipeline(
            proposals,
            amnen,
            FixedEmbedder(),
            summarizer=FixedSummarizer(),
            threshold=0.5,
            exemplar_rows=[],
        )

        self.assertEqual((result.summarized, result.embedded, result.classified), (1, 1, 1))
        # `updated_at` is a trigger on `proposals`; if it moved, something wrote
        # there. Comparing the whole row is the point.
        self.assertEqual(self.proposals_row(), before)

        enrichment = self.enrichment_row()
        self.assertEqual(enrichment["classification_summary"], CLASSIFICATION_SUMMARY)
        self.assertEqual(enrichment["public_summary"], PUBLIC_SUMMARY)
        self.assertEqual(enrichment["summary_status"], "complete")
        self.assertEqual(list(enrichment["embedding"]), TRAFIK_VECTOR)
        self.assertEqual(enrichment["amne"], "Trafik")
        self.assertFalse(enrichment["needs_embed"])


if __name__ == "__main__":
    unittest.main()
