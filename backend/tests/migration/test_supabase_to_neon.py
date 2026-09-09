"""The ADR 0008 split, as a pure transform — no database at either end."""

import unittest

from migration.supabase_to_neon import (
    DROPPED_PROPOSAL_COLUMNS,
    ENRICHMENT_COLUMNS,
    PROPOSAL_COLUMNS,
    delisted_at_for,
    embedding_row,
    split_proposal,
    upsert_sql,
)

SUPABASE_ROW = {
    "id": "11111111-1111-1111-1111-111111111111",
    "municipality_safe_name": "falun-2080",
    "matter_id": "4711",
    "title": "Fler bänkar i parken",
    "description": "Det behövs fler bänkar.",
    "summary": None,
    "concerns": None,
    "send_to": "Kultur- och fritidsnämnden",
    "end_date": "2026-05-01T00:00:00+00:00",
    "votes": 42,
    "raw_decision": "Beslutad",
    "standardized_decision": "Beslut fattat",
    "progress_num": 4,
    "voting_active": False,
    "files": [{"name": "karta.pdf", "storage_url": "https://example.test/karta.pdf"}],
    "rostlank": "https://e-forslag.example.test/show/4711",
    "updated_at": "2026-09-01T10:00:00+00:00",
    "amne": "park",
    "content_hash": "abc123",
    "embedding": [0.1, 0.2, 0.3],
    "needs_embed": False,
    "classification_summary": "Bänkar.",
    "public_summary": "Fler bänkar i parken.",
    "summary_version": 2,
    "summary_source_hash": "def456",
    "summary_status": "done",
    "summary_attempts": 1,
    "summary_status_reason": None,
}


class SourceHalf(unittest.TestCase):
    def test_carries_the_source_owned_columns_verbatim(self):
        source, _ = split_proposal(SUPABASE_ROW)
        for column in ("title", "description", "summary", "concerns", "send_to",
                       "end_date", "votes", "raw_decision", "voting_active", "files"):
            self.assertEqual(source[column], SUPABASE_ROW[column], column)

    def test_carries_the_ingest_owned_rostlank(self):
        source, _ = split_proposal(SUPABASE_ROW)
        self.assertEqual(source["rostlank"], SUPABASE_ROW["rostlank"])

    def test_keeps_the_existing_id_so_public_links_survive(self):
        source, _ = split_proposal(SUPABASE_ROW)
        self.assertEqual(source["id"], SUPABASE_ROW["id"])

    def test_keeps_updated_at(self):
        source, _ = split_proposal(SUPABASE_ROW)
        self.assertEqual(source["updated_at"], SUPABASE_ROW["updated_at"])

    def test_carries_no_derived_column(self):
        source, _ = split_proposal(SUPABASE_ROW)
        for column in ("amne", "embedding", "content_hash", "public_summary",
                       "summary_status", "needs_embed"):
            self.assertNotIn(column, source)

    def test_drops_standardized_decision_and_progress_num(self):
        source, enrichment = split_proposal(SUPABASE_ROW)
        for column in DROPPED_PROPOSAL_COLUMNS:
            self.assertNotIn(column, source, column)
            self.assertNotIn(column, enrichment, column)

    def test_writes_the_not_null_default_when_supabase_has_null(self):
        source, _ = split_proposal({**SUPABASE_ROW, "voting_active": None})
        self.assertIs(source["voting_active"], False)

    def test_source_keys_are_exactly_the_schema_columns(self):
        source, _ = split_proposal(SUPABASE_ROW)
        self.assertEqual(set(source), set(PROPOSAL_COLUMNS))


class DerivedHalf(unittest.TestCase):
    def test_carries_the_derived_columns(self):
        _, enrichment = split_proposal(SUPABASE_ROW)
        for column in ("amne", "content_hash", "needs_embed", "classification_summary",
                       "public_summary", "summary_version", "summary_source_hash",
                       "summary_status", "summary_attempts", "summary_status_reason"):
            self.assertEqual(enrichment[column], SUPABASE_ROW[column], column)

    def test_is_keyed_on_municipality_and_matter(self):
        _, enrichment = split_proposal(SUPABASE_ROW)
        self.assertEqual(enrichment["municipality_safe_name"], "falun-2080")
        self.assertEqual(enrichment["matter_id"], "4711")

    def test_enrichment_keys_are_exactly_the_schema_columns(self):
        _, enrichment = split_proposal(SUPABASE_ROW)
        self.assertEqual(set(enrichment), set(ENRICHMENT_COLUMNS))

    def test_summary_attempts_defaults_to_zero(self):
        _, enrichment = split_proposal({**SUPABASE_ROW, "summary_attempts": None})
        self.assertEqual(enrichment["summary_attempts"], 0)

    def test_embedding_travels_separately_from_the_bulk_pass(self):
        _, enrichment = split_proposal(SUPABASE_ROW)
        self.assertNotIn("embedding", enrichment)
        self.assertEqual(
            embedding_row(SUPABASE_ROW),
            {
                "municipality_safe_name": "falun-2080",
                "matter_id": "4711",
                "embedding": [0.1, 0.2, 0.3],
            },
        )

    def test_embedding_components_are_floats(self):
        # JSON decodes an exact 0 as an int, and Postgres has no array type for
        # a list of mixed ints and floats.
        row = embedding_row({**SUPABASE_ROW, "embedding": [0, 0.5, 1]})
        self.assertEqual(row["embedding"], [0.0, 0.5, 1.0])
        self.assertTrue(all(isinstance(v, float) for v in row["embedding"]))

    def test_no_embedding_row_when_there_is_no_embedding(self):
        self.assertIsNone(embedding_row({**SUPABASE_ROW, "embedding": None}))
        self.assertIsNone(embedding_row({**SUPABASE_ROW, "embedding": []}))


class Delisting(unittest.TestCase):
    """ADR 0002's sentinel becomes ADR 0008's timestamp."""

    def test_orphan_sentinel_in_raw_decision_becomes_a_delisted_timestamp(self):
        row = {**SUPABASE_ROW, "raw_decision": "Ej längre listad"}
        self.assertEqual(delisted_at_for(row), SUPABASE_ROW["updated_at"])
        _, enrichment = split_proposal(row)
        self.assertEqual(enrichment["delisted_at"], SUPABASE_ROW["updated_at"])

    def test_orphan_sentinel_in_standardized_decision_alone_still_counts(self):
        # orphan_patch_for_row stamps raw_decision only when it is empty. A
        # Förslag delisted while carrying a label the Kommun had published is
        # marked in standardized_decision alone — and if that label maps to a
        # visible Status, missing it republishes a Förslag reconcile took down.
        row = {
            **SUPABASE_ROW,
            "raw_decision": "Beslutad",
            "standardized_decision": "Ej längre listad",
        }
        self.assertEqual(delisted_at_for(row), SUPABASE_ROW["updated_at"])
        source, enrichment = split_proposal(row)
        self.assertEqual(enrichment["delisted_at"], SUPABASE_ROW["updated_at"])
        # and the Kommun's own label is still migrated untouched
        self.assertEqual(source["raw_decision"], "Beslutad")

    def test_the_sentinel_in_both_columns_is_the_same_delisting(self):
        row = {
            **SUPABASE_ROW,
            "raw_decision": "Ej längre listad",
            "standardized_decision": "Ej längre listad",
        }
        self.assertEqual(delisted_at_for(row), SUPABASE_ROW["updated_at"])

    def test_a_visible_status_is_not_delisting(self):
        row = {**SUPABASE_ROW, "standardized_decision": "Beslut fattat"}
        self.assertIsNone(delisted_at_for(row))

    def test_raw_decision_is_still_migrated_verbatim(self):
        source, _ = split_proposal({**SUPABASE_ROW, "raw_decision": "Ej längre listad"})
        self.assertEqual(source["raw_decision"], "Ej längre listad")

    def test_an_ordinary_raw_decision_is_not_delisting(self):
        self.assertIsNone(delisted_at_for(SUPABASE_ROW))

    def test_a_missing_raw_decision_is_not_delisting(self):
        self.assertIsNone(delisted_at_for({**SUPABASE_ROW, "raw_decision": None}))

    def test_last_seen_in_active_feed_has_no_source_and_stays_null(self):
        _, enrichment = split_proposal(SUPABASE_ROW)
        self.assertIsNone(enrichment["last_seen_in_active_feed_at"])


class UpsertSql(unittest.TestCase):
    def test_updates_every_non_key_column_on_conflict(self):
        sql = upsert_sql("proposals", ("municipality_safe_name", "matter_id", "votes"),
                         ("municipality_safe_name", "matter_id"))
        self.assertIn("ON CONFLICT (municipality_safe_name, matter_id)", sql)
        self.assertIn("DO UPDATE SET votes = EXCLUDED.votes", sql)

    def test_does_nothing_when_every_column_is_a_key(self):
        sql = upsert_sql("amnen", ("label",), ("label",))
        self.assertTrue(sql.endswith("DO NOTHING"))


if __name__ == "__main__":
    unittest.main()
