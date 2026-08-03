-- Ämne pipeline (#38 / ADR 0003): product Ämne on Förslag + national vocabulary.
-- Column name amne (ASCII) matches rostlank convention; product term is Ämne.

ALTER TABLE proposals
  ADD COLUMN IF NOT EXISTS amne TEXT;

ALTER TABLE proposals
  ADD COLUMN IF NOT EXISTS content_hash TEXT;

ALTER TABLE proposals
  ADD COLUMN IF NOT EXISTS embedding double precision[];

ALTER TABLE proposals
  ADD COLUMN IF NOT EXISTS needs_embed BOOLEAN NOT NULL DEFAULT false;

CREATE TABLE IF NOT EXISTS amnen (
  label TEXT PRIMARY KEY,
  -- Mean prototype from Göteborg exemplars; filled by embed/classify job.
  prototype double precision[],
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Lock down from anon/authenticated. Sync + embed/classify use the service
-- role key, which bypasses RLS; no public policies on purpose (pipeline
-- storage first — Ämne is not a visitor API contract yet).
ALTER TABLE amnen ENABLE ROW LEVEL SECURITY;

-- One-shot backfill: copy Göteborg Gäller into product Ämne and seed vocabulary.
UPDATE proposals
SET amne = NULLIF(BTRIM(concerns), '')
WHERE municipality_safe_name = 'goteborg-1480'
  AND concerns IS NOT NULL
  AND NULLIF(BTRIM(concerns), '') IS NOT NULL
  AND amne IS NULL;

INSERT INTO amnen (label)
SELECT DISTINCT NULLIF(BTRIM(concerns), '')
FROM proposals
WHERE municipality_safe_name = 'goteborg-1480'
  AND NULLIF(BTRIM(concerns), '') IS NOT NULL
ON CONFLICT (label) DO NOTHING;

-- Existing rows need embeddings (and prototypes) from the separate job.
UPDATE proposals
SET needs_embed = true
WHERE embedding IS NULL;
