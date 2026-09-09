-- The sync's own bookkeeping: what each run did, and what it was given.
--
-- Two tables, both written only by `jobs.sync_proposals` (and by the ops
-- single-Kommun sync, which is the same job). Neither describes a Förslag, so
-- neither belongs to ADR 0008's three ownership groups — they record the
-- *ingest*, not its output.

-- ---------------------------------------------------------------------------
-- sync_runs — one row per Kommun per sync attempt
-- ---------------------------------------------------------------------------
--
-- Per-Kommun isolation is the point. The daily job walks 53 Kommuner and one
-- broken feed must not fail the other 52: a Kommun that throws records its own
-- 'failed' row with the error and the run carries on. The row is therefore
-- written in three moves — 'running' at the start, then 'succeeded' or
-- 'failed' — so a job killed mid-flight leaves visible evidence rather than no
-- evidence, which is the case a summary counter printed at the end cannot
-- distinguish from "never started".
--
-- There is deliberately no run-wide parent row. A "run" is not a transaction:
-- the whole reason this table exists is that its rows succeed and fail
-- independently, and a parent status would have to invent a rule for
-- "17 of 53 failed" that nothing needs.

CREATE TABLE sync_runs (
  id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),

  -- RESTRICT for the reason every other child of municipalities has it: see
  -- the note above `efterfragan` in 0001. A Kommun's sync history is evidence
  -- about its feed, and ADR 0007 says we cannot assume a feed is re-fetchable.
  municipality_safe_name TEXT NOT NULL
                           REFERENCES municipalities (safe_name) ON DELETE RESTRICT,

  started_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
  finished_at            TIMESTAMPTZ,

  -- rows_seen is what the feeds offered; rows_upserted is what reached
  -- `proposals`. They differ when a row carries no matter_id, and the gap is
  -- the first thing worth looking at when a Kommun's count moves.
  rows_seen              INTEGER NOT NULL DEFAULT 0,
  rows_upserted          INTEGER NOT NULL DEFAULT 0,

  status                 TEXT NOT NULL DEFAULT 'running',
  error                  TEXT,

  CONSTRAINT sync_runs_status CHECK (status IN ('running', 'succeeded', 'failed')),

  -- A failure has to say why. The error text is the only thing distinguishing
  -- "this Kommun's feed is down" from "this Kommun has no Förslag", and both
  -- otherwise look like a run that wrote nothing.
  CONSTRAINT sync_runs_failed_has_error CHECK (status <> 'failed' OR error IS NOT NULL)
);

-- "How did this Kommun's last few runs go?" is the only question asked of it.
CREATE INDEX idx_sync_runs_municipality_started
  ON sync_runs (municipality_safe_name, started_at DESC);

-- ---------------------------------------------------------------------------
-- sync_raw_payloads — the feed as fetched, before anything transformed it
-- ---------------------------------------------------------------------------
--
-- Raw first, transform second, so that a transform bug is recoverable without
-- re-fetching. That matters more here than it looks: re-fetching means walking
-- a Kommun's whole archive one detail page at a time behind a rate limit, and
-- ADR 0007 records that we do not know whether an archived feed still serves
-- what it served yesterday. A landed payload is the only copy of the answer.
--
-- One row per Kommun, replaced each run rather than appended. The guarantee
-- wanted is "the transform can be re-run over exactly what this fetch saw",
-- which needs the latest payload, not a history of them; appending would grow
-- by the whole corpus every day for a question nobody asks. `sync_run_id` ties
-- the payload to the attempt that produced it, and survives that attempt's row
-- being pruned.

CREATE TABLE sync_raw_payloads (
  municipality_safe_name TEXT PRIMARY KEY
                           REFERENCES municipalities (safe_name) ON DELETE RESTRICT,
  sync_run_id            UUID REFERENCES sync_runs (id) ON DELETE SET NULL,
  fetched_at             TIMESTAMPTZ NOT NULL DEFAULT now(),

  -- The extractor's output, unmodified: the list-feed items with their detail
  -- pages merged in, plus the active/archived membership and the
  -- orphan-stamp permission that reconcile cannot re-derive afterwards
  -- (a softened archived fetch is indistinguishable from an empty archive
  -- once the payload is flattened).
  payload                JSONB NOT NULL
);
