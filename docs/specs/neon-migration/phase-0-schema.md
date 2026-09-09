# Phase 0 — Schema definition and data migration

**Blocks every other phase. Single agent.** Read ADR 0008 (ownership split),
ADR 0009 (status by join, `progress_num` dropped) and ADR 0007 (migrate, don't
re-ingest) before planning.

## Why this phase exists

There is no `CREATE TABLE proposals` anywhere in the repo. Migrations 004/006/007/010
`ALTER` a table nothing creates, so the database cannot be built from source. The
schema reconstruction and the new Neon migration are **the same deliverable** — write
the ADR 0008 shape as the Neon migration itself. Do not port the old migrations
forward one by one.

## Deliverable 1 — the schema

Per ADR 0008, every column on a Förslag belongs to exactly one writer:

- **Source-owned** — mirrors what the Kommun published; only the sync writes them:
  `title`, `description`, `summary`, `concerns`, `send_to`, `end_date`, `votes`,
  `raw_decision`, `voting_active`, `files`. Not immutable (votes and `voting_active`
  change daily), but nothing other than the sync may touch them.
- **Ingest-owned** — constructed at aggregation time, written once on insert, never
  rewritten. Currently only `rostlank`, so a Kommun changing `base_url` or being
  disconnected cannot rewrite vote links of Förslag aggregated years earlier.
- **Derived** — everything Mitt Förslag computes (Ämne, embeddings, generated
  summaries, delisting). Lives in a separate `proposal_enrichment` table keyed by
  `(municipality_safe_name, matter_id)`, so a full re-ingest cannot damage it by
  construction rather than by convention.

Plus a `proposals_public` view composing the three, which:

- Joins `decision_mappings` on `(municipality_safe_name, raw_decision)` to produce
  Status. Status is **not** stored on the Förslag (ADR 0009).
- **Fails closed**: an unmapped `raw_decision` resolves to no Status and the Förslag
  is *omitted*. A NULL `raw_decision` (Kommun has said nothing yet) stays **visible** —
  that is the 329 currently-active Förslag. These two cases must not be conflated.
- Resolves *Ej längre listad* from enrichment's `last_seen_in_active_feed_at` /
  `delisted_at` timestamps, not from a stamped string (ADR 0002 as amended by 0008).
- **Keeps the current public field names.** The visitor API contract does not change.

## Deliverable 2 — drift to resolve while doing it

- Live `proposals` has an `updated_at` column absent from both the migrations and
  `frontend/src/types.ts`. Decide deliberately and say what you decided.
- Migration 001 creates `liked_proposals` and `user_proposals`; both 404 in
  production. **Drop them** — do not carry them into the new schema.
- `decision_mappings` is defined with `raw_label`/`category` in migration 003 but used
  as `raw_decision`/`standardized_decision` in migration 008 and all code. **Define it
  once, correctly** — the names the code actually uses.
- Two migrations are both numbered 007. The new schema supersedes both; make sure the
  new numbering cannot collide.
- `has_embedding(proposals)` (migration 007) existed only for PostgREST. **Drop it.**
- `apply_ops_decision_mapping` (migration 008) is **deleted** — with Status computed by
  join there is nothing left to reapply (ADR 0009).

## Deliverable 3 — drop `progress_num` (ADR 0009)

Dropped entirely, not normalised. Not carried into the new schema, not stored on
`decision_mappings`, not exposed by `proposals_public`. Remove it from:

- `frontend/src/types.ts:27` and `frontend/src/lib/adminApi.ts:60` — **type
  declarations only, nothing reads them.** These two deletions are the *only*
  permitted edits under `frontend/`.
- The ops pass-through in `backend/api/lib/opsDecisionMappings.js`,
  `backend/api/routes/admin-decision-mappings.js`,
  `backend/api/routes/admin-municipalities.js`, `backend/api/routes/admin-sync.js`.

This is the one visitor-adjacent shape change in the migration, and it is safe
because no surface renders it.

## Deliverable 4 — the data migration script

ADR 0007 is migrate-and-transform, **not** re-ingest: per-Kommun history depth varies
from 2017 (Göteborg) to 2024 (Gävle, Sundsvall), and deleting first would make it
unrecoverable whether that reflects adoption or feed truncation.

Write a repeatable, re-runnable script that reads the existing Supabase rows
(`SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY` in `backend/.env.local`) and loads them
into the new shape — source columns to `proposals`, derived data to
`proposal_enrichment`, `standardized_decision` and `progress_num` dropped on the floor
since Status is now a join.

**Execute it against your own Neon dev branch to prove it works, and report row
counts.** Expected corpus: 7,578 Förslag across 53 Kommuner, 7,394 with embeddings.
Do **not** run it against the `production` branch — that apply is gated to the human.

## Done when

Schema migration applies cleanly to an empty database; the data migration runs on your
dev branch with reported counts reconciling against the expected corpus;
`proposals_public` returns the right rows under all three Status cases (mapped,
unmapped, NULL `raw_decision`); tests and typecheck pass.
