# Phase 2 — Ingest pipeline rework and the ADR 0007 verification

**Depends on Phase 1 (both halves merged into your base). Independent of Phase 3.**

## Part 1 — rework `src/jobs/sync_proposals.py`

Per in-system Kommun:

1. Fetch **both** the active and the archived feeds from `municipalities`.
2. **Land the raw payload as JSONB before transforming.** Raw first, transform second —
   so a transform bug is recoverable without re-fetching.
3. **Upsert source columns only** (ADR 0008). The sync may never write ingest-owned
   `rostlank` on an existing row, and may never write enrichment.
4. **Reconcile absences into `delisted_at`** rather than stamping a status string
   (ADR 0002 as amended by 0008). Delisting is an auditable timestamp.

## Part 2 — add a `sync_runs` table

Columns: Kommun, started, finished, rows seen, rows upserted, status, error.

**Per-Kommun isolation is the point: one broken feed must not fail the whole run.**
A Kommun that throws records its error row and the run continues.

## Part 3 — run the ingest and diff it against the migrated data

This is the ADR 0007 verification and **the reason the migrate-don't-re-ingest
decision was made.** Run it against your own Neon dev branch, never `production`.

The question it answers: per-Kommun history depth varies from 2017 (Göteborg) through
2019 (Hudiksvall) to 2024-02 (Gävle, Sundsvall). **Is that when each Kommun started, or
how far its `archiveddata` feed still reaches?** Nobody knows, and a re-ingest into an
empty schema would have destroyed the evidence.

Produce a written diff report — per Kommun, rows in the migration vs. rows the ingest
sees, and what is missing on each side. **Commit the report to the repo** (under
`docs/handoffs/` or `docs/specs/neon-migration/`). It is the artefact that decides
whether Supabase can be decommissioned, so it must outlive your branch.

State plainly whether archived feeds truncate. If the answer is ambiguous, say so —
do not round it to a clean conclusion.

## Reference points

7,578 Förslag across 53 Kommuner; 7,394 have embeddings; corpus spans 2017-04 to
2026-11. All 5,847 non-Göteborg `rostlank` values match `{base_url}/show/{matter_id}`
exactly; all 1,732 Göteborg rows have NULL `rostlank`.

## Deliberately not yours

Göteborg's missing Röstlänk, and running the summarizer (`summary_status='pending'`
for all 5,846 non-Göteborg rows — it has never run). Both filed as tickets.

## Done when

`sync_proposals.py` follows the four rules above; `sync_runs` exists and isolates
per-Kommun failure; the ingest has actually run on your dev branch; the diff report is
committed; tests and typecheck pass.
