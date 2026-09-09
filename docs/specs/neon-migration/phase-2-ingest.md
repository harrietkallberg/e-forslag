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

## Critical — `delisted_at` is a determination, not an absence

Phase 0 changed how delisting resolves, and **the burden landed on your reconcile.**
Read `docs/adr/0011-*`, ADR 0002, and the `delisted_at` comment in
`backend/migrations/neon/0001_initial_schema.sql` before you write a line of it.

`proposals_public` now reads `delisted_at IS NOT NULL → 'Ej längre listad'`
**unconditionally**, as its first branch. It no longer recomputes ADR 0002's "unless it
already had some other Avslutat Status" test on read — because that test cannot survive
a read: an operator mapping the Kommun's raw label months later would flip the outcome
and republish a Förslag reconcile had taken down.

So **reconcile owns ADR 0002's decision now**, and must record its outcome:

1. **Set `delisted_at`** only when the Förslag is in neither the active nor the archived
   feed **AND** its leftover Status was empty or *Röstning pågår*.
2. **Do not set it** when the Förslag already had some other Avslutat Status — that
   Status is kept, and *not setting the timestamp* is how you express that. Setting it
   anyway silently hides a Förslag that ADR 0002 says stays visible.
3. **Clear it when a Förslag reappears** in either feed. A transient feed glitch must
   not hide a Förslag permanently — nothing else can undo the determination, since no
   mapping change reaches it.
4. **Populate `last_seen_in_active_feed_at`.** Phase 0 created the column and left it
   inert; the migration never fills it. It is the audit trail behind every delisting.

Test all four. Phase 0 pinned the read side with
`test_delisting_wins_over_a_later_mapping_of_the_raw_label` and
`test_a_leftover_avslutat_status_is_kept_by_not_delisting_it` in
`backend/tests/migration/test_proposals_public_view.py` — mirror them on the write side.

Getting rule 2 wrong hides Förslag that should be visible; getting rule 3 wrong hides
them forever. Neither failure is visible from the view alone.

## Notes from wave 1

- **Rule 3 above (clear `delisted_at` on return) is already implemented** by Phase 1b as
  `relist_matter_ids` in `backend/src/etl/load/reconcile.py`. Do not duplicate it —
  verify it, and extend it to your reworked pipeline.
- **`orphan_fallback` is dead but still threaded** through `sync_proposals.main` →
  `sync_municipality_direct` → `plan_reconcile`, marked with a comment. Removing it
  changes the admin-sync HTTP body the Node API consumes, so it was deferred to you.
  Remove it on both sides together, or say why not.
- The reconcile in `backend/api/lib/adminSync.js` (Node) and the one in
  `backend/src/etl/load/reconcile.py` (Python) must agree. Read both before changing
  either.
