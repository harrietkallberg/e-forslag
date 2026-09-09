# Neon replaces Supabase for Postgres and file storage

Mitt Förslag moves its database and its bifogade filer from Supabase to Neon (`raspy-scene-89012774`, eu-central-1), because Supabase pauses an inactive free project until an operator manually restores it, while Neon suspends compute and resumes it automatically on the next connection. Neon Object Storage takes over the `proposal_files` bucket rather than a third provider, so files branch with the database and a branched proposal row's `storage_url` still resolves. Existing rows are migrated and transformed into the new schema rather than re-ingested from source: per-Kommun history depth varies from 2017 (Göteborg) to 2024 (Gävle, Sundsvall), and until a re-ingest has been diffed against the migrated data we do not know whether that reflects when each Kommun started or how far its `archiveddata` feed still reaches — deleting first would make the answer unrecoverable.

## Consequences

- Losing PostgREST means every `supabase.from(...)` call becomes SQL: ~20 sites in `backend/api`, ~20 in `backend/src`. The Node API becomes the only door to the data, which structurally removes the anon-key exposure that made `proposals` publicly readable.
- `has_embedding(proposals)` (migration `007_amne_sync_has_embedding.sql`) existed only for PostgREST and is dropped.
- The free plan retains 6 hours of history (`history_retention_seconds: 21600`), so a snapshot schedule must be configured — see ADR 0009 for why that matters more than it used to. **Amended 2026-09-09: the six-hour window is accepted and no snapshot schedule is being configured** — see the amendment below.

## Amendment, 2026-09-09 — the six-hour window is accepted

The consequence above asked for a snapshot schedule. There is none to be had on this plan, and the user decided on 2026-09-09 to accept the window rather than pay for or work around one. Retention is unchanged at `history_retention_seconds: 21600`.

- **A schedule cannot be configured.** The project's subscription is `free_v3`; `set_snapshot_schedule` returns `HTTP 404 backup schedule creation is not enabled for this project`. Manual snapshots are refused on non-root branches (`HTTP 400 not allowed to snapshot non-root branch`), so the only snapshottable branch is the root branch `production` — which no agent may touch.
- **What six hours would lose for good is covered.** The Förslag are re-scrapable: `sync_proposals` reads them back out of the Kommun feeds nightly. The data that is not re-scrapable is `decision_mappings` — every row a human judgement, and load-bearing since ADR 0009 made Status a join onto it — and the per-Kommun feed configuration, which is operator-entered. Both are exported to tracked `backend/backups/` and committed daily by `.github/workflows/backup-reference-data.yml`: a copy that survives losing the Neon account entirely, and a diffable audit trail besides.
- **The accepted cost, stated plainly: `proposal_enrichment` is not covered.** Embeddings and generated summaries are neither re-scrapable nor backed up. Losing the database more than six hours after the fact means recomputing them — a full embedding run plus whatever summaries exist by then. That is money and time rather than unrecoverable data, which is why it was judged acceptable.

A plan upgrade was rejected on cost and a CI workflow calling the Neon snapshot API was rejected on security (it needs an account-wide Neon API key as a repository secret). `docs/handoffs/2026-09-09-neon-migration-handoff.md` carries the full rationale, the rejected alternatives and the exact call to make if the plan ever changes; do not re-propose them from here.

## Considered Options

- **Stay on Supabase** — rejected: the pausing is the reason for the move.
- **Keep Supabase purely as a bucket** — rejected: it keeps the pausing dependency alive for exactly the assets visitors load.
- **Cloudflare R2 or Vercel Blob** — rejected: a third provider, and one shared bucket across all branches leaves dangling attachment URLs on any branch.
- **Re-ingest from source into an empty schema** — rejected: silently destroys history if any archived feed serves a rolling window.
