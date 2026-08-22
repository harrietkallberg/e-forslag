-- Generated summaries + lifecycle for non-Göteborg Ämne classification.
-- Göteborg keeps source Sammanfattning; do not LLM-summarize or re-embed GBG
-- solely for this migration. Non-Göteborg rows (Aktivt and Avslutat) are
-- queued for summarization; production amne stays until a later classify.

ALTER TABLE proposals
  ADD COLUMN IF NOT EXISTS classification_summary TEXT;

ALTER TABLE proposals
  ADD COLUMN IF NOT EXISTS public_summary TEXT;

ALTER TABLE proposals
  ADD COLUMN IF NOT EXISTS summary_version INTEGER;

ALTER TABLE proposals
  ADD COLUMN IF NOT EXISTS summary_source_hash TEXT;

ALTER TABLE proposals
  ADD COLUMN IF NOT EXISTS summary_status TEXT;

ALTER TABLE proposals
  ADD COLUMN IF NOT EXISTS summary_attempts INTEGER NOT NULL DEFAULT 0;

ALTER TABLE proposals
  ADD COLUMN IF NOT EXISTS summary_status_reason TEXT;

UPDATE proposals
SET
  summary_status = 'pending',
  summary_attempts = 0,
  needs_embed = false
WHERE municipality_safe_name <> 'goteborg-1480';

CREATE TABLE IF NOT EXISTS amne_shadow_evaluations (
  municipality_safe_name TEXT NOT NULL,
  matter_id TEXT NOT NULL,
  title TEXT,
  current_amne TEXT,
  candidate_amne TEXT,
  cosine_score DOUBLE PRECISION,
  classification_summary TEXT,
  public_summary TEXT,
  summary_status TEXT,
  summary_status_reason TEXT,
  source_excerpt TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (municipality_safe_name, matter_id)
);

ALTER TABLE amne_shadow_evaluations ENABLE ROW LEVEL SECURITY;
