-- Mitt Förslag on Neon — initial schema.
--
-- This file is the whole database. It replaces the Supabase migration series in
-- ../supabase-legacy/, which could never build a database from source: 004, 006,
-- 007 and 010 ALTER a `proposals` table that no migration creates. Rather than
-- port eleven files forward, the schema is reconstructed here in the shape
-- ADR 0008 asks for (ADR 0007 for the vendor move, ADR 0009 for Status).
--
-- Ownership (ADR 0008). Every column on a Förslag has exactly one writer:
--
--   source-owned   mirrors what the Kommun published; only the sync writes it.
--                  Not immutable — votes and voting_active change daily — but
--                  nothing other than the sync may touch it.
--   ingest-owned   constructed at aggregation time, written once on insert and
--                  never rewritten. Currently only `rostlank`, so that a Kommun
--                  editing base_url cannot rewrite vote links of Förslag
--                  aggregated years earlier.
--   derived        everything Mitt Förslag computes (Ämne, embeddings, generated
--                  summaries, delisting). Lives in `proposal_enrichment`, so a
--                  full re-ingest cannot damage it by construction.
--
-- Status is not stored anywhere (ADR 0009). `proposals_public` computes it.
--
-- Deliberately absent, and why:
--   liked_proposals, user_proposals   never existed in production (both 404).
--   has_embedding(proposals)          existed only for PostgREST (ADR 0007).
--   apply_ops_decision_mapping()      Status is a join; nothing to reapply (0009).
--   proposals.standardized_decision   derived on read by proposals_public (0009).
--   proposals.progress_num            dropped entirely, not normalised (0009).
--   ROW LEVEL SECURITY                Supabase's anon/authenticated roles are
--                                     gone. The Node API is the only door, which
--                                     is the structural fix ADR 0007 wanted.

-- Applied as one transaction by `python -m migration.apply_schema`.

-- ---------------------------------------------------------------------------
-- municipalities — the Kommun registry (operator-owned)
-- ---------------------------------------------------------------------------

CREATE TABLE municipalities (
  -- The official SCB code is the identifier; safe_name is the join key used
  -- everywhere else, so it carries its own UNIQUE constraint.
  municipality_code                  INTEGER PRIMARY KEY,
  safe_name                          TEXT NOT NULL UNIQUE,
  proper_name                        TEXT NOT NULL,

  -- Ansluten kommun == in_system. Staged kommuner keep their URLs at
  -- in_system = false (ADR 0006 / ADR 0010).
  in_system                          BOOLEAN NOT NULL DEFAULT false,
  active_url                         TEXT,
  archived_url                       TEXT,
  -- Standard-provider portal root; Röstlänk is `{base_url}/show/{matter_id}`.
  base_url                           TEXT,

  -- When the open staging began; NULL whenever there is none. Set by the
  -- connect *stage* request, cleared by *confirm* (ADR 0010). Staging is a
  -- working state, not a resting one, so it is timed: this is what lets an ops
  -- surface show a staging's **age** — an abandoned attempt is then visible
  -- rather than indistinguishable from a deliberate one — and what
  -- connectKommun.expireStagedKommuner reads to end a staging nobody
  -- confirmed. Deliberately not the same fact as
  -- `in_system = false`: 237 kommuner are simply not Ansluten and were never
  -- staged at all.
  staged_at                          TIMESTAMPTZ,

  -- When the staging's one-Kommun sync last succeeded, and NULL until it has.
  -- ADR 0006 requires that a partial or failed sync cannot flip Ansluten; once
  -- connect is two requests (ADR 0010) that guarantee has to survive between
  -- them, because *confirm* cannot see whether *stage*'s sync worked. Opening
  -- a staging clears it, a successful mirror sets it, and confirm refuses
  -- while it is NULL — so a Kommun can never become Ansluten carrying broken
  -- or absent Förslag.
  staged_synced_at                   TIMESTAMPTZ,

  -- Whether the Kommun was Ansluten when the open staging began; NULL whenever
  -- there is none. This is what makes expiry safe to run unattended. An
  -- abandoned staging is discarded — its mirrored Förslag deleted — and that
  -- is right for a Kommun nobody ever connected, whose Förslag reached no
  -- visitor. It would be destructive for a Kommun that was already Ansluten
  -- and was merely being restaged with corrected feed URLs: a fortnight of
  -- operator silence would then delete a live Kommun's Förslag and take it off
  -- every visitor surface. Expiry reads this and reverts such a Kommun to
  -- Ansluten instead, deleting nothing. Recorded when the staging opens,
  -- because a fortnight later nothing else remembers which case it was.
  staged_prior_in_system             BOOLEAN,

  -- Geography for the Startsida map.
  center_x                           DOUBLE PRECISION,
  center_y                           DOUBLE PRECISION,
  coordinates                        TEXT,

  -- Tröskel. `voting_threshold` alone is an estimate; it is only trusted once
  -- an operator has confirmed it (ADR 0010).
  voting_threshold                   INTEGER,
  voting_threshold_manually_verified BOOLEAN NOT NULL DEFAULT false,

  -- Set by check_decision_mappings; an unmapped label now hides Förslag (0009).
  -- Present in production but in none of the legacy migrations.
  missing_decision_map               BOOLEAN NOT NULL DEFAULT false,

  last_fetched                       TIMESTAMPTZ,
  created_at                         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_municipalities_in_system
  ON municipalities (in_system)
  WHERE in_system;

-- Ops reads the open stagings on every list, to age and expire them.
CREATE INDEX idx_municipalities_staged_at
  ON municipalities (staged_at)
  WHERE staged_at IS NOT NULL;

-- ---------------------------------------------------------------------------
-- proposals — source-owned and ingest-owned columns only (ADR 0008)
-- ---------------------------------------------------------------------------

CREATE TABLE proposals (
  -- Surrogate key. The public API has always returned it and
  -- frontend/src/types.ts declares `id: string`, so it stays; the data
  -- migration carries the existing uuids across unchanged.
  id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),

  -- Natural key. Every upsert, and proposal_enrichment, key on this pair.
  -- ON DELETE RESTRICT: see the note above efterfragan.
  municipality_safe_name TEXT NOT NULL
                           REFERENCES municipalities (safe_name) ON DELETE RESTRICT,
  matter_id              TEXT NOT NULL,

  -- Source-owned: only the sync may write these.
  title                  TEXT,
  description            TEXT,
  summary                TEXT,
  concerns               TEXT,
  send_to                TEXT,
  end_date               TIMESTAMPTZ,
  votes                  INTEGER,
  raw_decision           TEXT,
  voting_active          BOOLEAN NOT NULL DEFAULT false,
  files                  JSONB,

  -- Ingest-owned: written once at aggregation, never rewritten (ADR 0008).
  rostlank               TEXT,

  -- Audit. Present in production but in neither the legacy migrations nor
  -- frontend/src/types.ts; kept because the public JSON already carries it.
  -- Maintained by the trigger below so no writer has to remember, and so it
  -- cannot lie.
  updated_at             TIMESTAMPTZ NOT NULL DEFAULT now(),

  UNIQUE (municipality_safe_name, matter_id)
);

CREATE INDEX idx_proposals_municipality
  ON proposals (municipality_safe_name);

-- proposals_public joins decision_mappings on this pair.
CREATE INDEX idx_proposals_municipality_raw_decision
  ON proposals (municipality_safe_name, raw_decision);

-- Kommunsidan and the filters default to Aktiva förslag.
CREATE INDEX idx_proposals_voting_active
  ON proposals (municipality_safe_name)
  WHERE voting_active;

-- ---------------------------------------------------------------------------
-- proposal_enrichment — everything Mitt Förslag derives (ADR 0008)
-- ---------------------------------------------------------------------------
--
-- Intentionally NOT foreign-keyed to proposals. The point of the split is that
-- a full re-ingest cannot damage derived data; an ON DELETE CASCADE would hand
-- exactly that power back to the ingest. An enrichment row for a Förslag that
-- is no longer in `proposals` is inert — proposals_public joins from proposals
-- outwards, so it simply does not appear.

CREATE TABLE proposal_enrichment (
  municipality_safe_name      TEXT NOT NULL,
  matter_id                   TEXT NOT NULL,

  -- Ämne (ADR 0003). Copied from Göteborg's `concerns` where present,
  -- otherwise assigned by the embed/classify job.
  amne                        TEXT,
  content_hash                TEXT,
  embedding                   DOUBLE PRECISION[],
  needs_embed                 BOOLEAN NOT NULL DEFAULT false,

  -- Generated summaries. `public_summary` overrides the source summary on
  -- visitor surfaces; the source summary/description are never deleted.
  classification_summary      TEXT,
  public_summary              TEXT,
  summary_version             INTEGER,
  summary_source_hash         TEXT,
  summary_status              TEXT,
  summary_attempts            INTEGER NOT NULL DEFAULT 0,
  summary_status_reason       TEXT,

  -- Delisting (ADR 0002 as amended by ADR 0008). proposals_public resolves
  -- *Ej längre listad* from these timestamps instead of stamping a string onto
  -- the Förslag.
  --
  -- `delisted_at` records a determination, not merely an absence: reconcile
  -- sets it when it found the Förslag in neither the active nor the archived
  -- feed AND its leftover Status was empty or Röstning pågår. ADR 0002's other
  -- branch — "leftover Status already other, keep existing Status" — is
  -- expressed by *not* setting it. That distinction has to live in the write,
  -- because it cannot be recovered from a later read: an operator who maps the
  -- Kommun's raw label afterwards would otherwise republish a Förslag that
  -- reconcile had taken down.
  --
  -- **The determination is maintained, not written once.** Reconcile sets it on
  -- positive absence and *clears* it on positive evidence of return — the
  -- Förslag appearing in the active feed, the archived feed, or the sync's own
  -- payload. Under the old shape this needed no rule: delisting was the
  -- sentinel string in `standardized_decision`, which the next upsert of a
  -- re-listed Förslag simply overwrote. Moving it to a timestamp is what
  -- removed that accident, so clearing has to be deliberate; without it a
  -- Förslag that comes back stays hidden for good, because the view below
  -- resolves `delisted_at` ahead of everything else. Only positive evidence
  -- clears it, so a failed archived fetch narrows the set that gets relisted
  -- rather than widening it, and can never republish by accident.
  -- See etl.load.reconcile.plan_reconcile (`relist_matter_ids`).
  last_seen_in_active_feed_at TIMESTAMPTZ,
  delisted_at                 TIMESTAMPTZ,

  created_at                  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at                  TIMESTAMPTZ NOT NULL DEFAULT now(),

  PRIMARY KEY (municipality_safe_name, matter_id)
);

CREATE INDEX idx_proposal_enrichment_needs_embed
  ON proposal_enrichment (municipality_safe_name)
  WHERE needs_embed;

CREATE INDEX idx_proposal_enrichment_summary_status
  ON proposal_enrichment (summary_status)
  WHERE summary_status IS NOT NULL;

-- ---------------------------------------------------------------------------
-- decision_mappings — the one place a raw label becomes a national Status
-- ---------------------------------------------------------------------------
--
-- Defined once, with the names the code actually uses. Legacy migration 003
-- declared raw_label/category; migration 008 and every call site since have
-- used raw_decision/standardized_decision. The latter wins.
--
-- This table is load-bearing (ADR 0009): it no longer only styles Förslag, it
-- decides whether visitors see them at all. It is also the only data in the
-- system that cannot be re-scraped — every row is a human judgement.

CREATE TABLE decision_mappings (
  id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  -- ON DELETE RESTRICT matters most here: losing this table hides 5,847 of
  -- 7,579 Förslag, and every row is a human judgement that cannot be
  -- re-scraped. See the note above efterfragan.
  municipality_safe_name TEXT NOT NULL
                           REFERENCES municipalities (safe_name) ON DELETE RESTRICT,
  raw_decision           TEXT NOT NULL,
  standardized_decision  TEXT NOT NULL,
  created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),

  -- One mapping per raw label per Kommun.
  UNIQUE (municipality_safe_name, raw_decision),

  -- The national Status set is closed and does not vary by Kommun (ADR 0005).
  -- A Kommun remaps its raw labels onto this set; it does not own a set.
  CONSTRAINT decision_mappings_national_status CHECK (
    standardized_decision IN (
      'Avvisat utan publicering',
      'Utreds ej, för få röster',
      'Ej längre listad',
      'Genomförs ej',
      'Utredning pågår',
      'Beslut fattat',
      'Röstning pågår',
      'Genomförs'
    )
  )
  -- No progress_num. It is functionally determined by Status, nothing reads it,
  -- and ordering by process stage belongs to the Status set — not to a column
  -- typed by hand on every mapping row (ADR 0009).
);

-- ---------------------------------------------------------------------------
-- amnen — the national Ämne vocabulary (ADR 0003)
-- ---------------------------------------------------------------------------

CREATE TABLE amnen (
  label      TEXT PRIMARY KEY,
  -- Mean prototype from Göteborg exemplars; filled by the embed/classify job.
  prototype  DOUBLE PRECISION[],
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- amne_shadow_evaluations — offline classifier comparison, no visitor surface
-- ---------------------------------------------------------------------------

CREATE TABLE amne_shadow_evaluations (
  municipality_safe_name TEXT NOT NULL,
  matter_id              TEXT NOT NULL,
  title                  TEXT,
  current_amne           TEXT,
  candidate_amne         TEXT,
  cosine_score           DOUBLE PRECISION,
  classification_summary TEXT,
  public_summary         TEXT,
  summary_status         TEXT,
  summary_status_reason  TEXT,
  source_excerpt         TEXT,
  created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (municipality_safe_name, matter_id)
);

-- ---------------------------------------------------------------------------
-- efterfragan — distinct anonymous client tokens per non-Ansluten Kommun
-- ---------------------------------------------------------------------------
-- Outreach signal only; not verified citizens. Tokens never leave the API.
--
-- Every child of municipalities is ON DELETE RESTRICT, not CASCADE. Deleting a
-- Kommun is not a routine operation: the registry holds all 290 Swedish
-- kommuner whether or not they are Ansluten, and ADR 0010's staged-kommun
-- expiry takes a Kommun off Ansluten rather than removing its row — nothing in
-- the product deletes one. A cascade would therefore buy no convenience, while
-- making one stray DELETE destroy that Kommun's decision_mappings, which
-- ADR 0009 calls the only data in the system that cannot be re-scraped, along
-- with Förslag whose history ADR 0007 says we cannot assume is re-fetchable.
-- RESTRICT fails loudly instead, and makes the operator mean it.

CREATE TABLE efterfragan (
  id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  client_token           TEXT NOT NULL,
  municipality_safe_name TEXT NOT NULL
                           REFERENCES municipalities (safe_name) ON DELETE RESTRICT,
  created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (client_token, municipality_safe_name)
);

CREATE INDEX idx_efterfragan_municipality
  ON efterfragan (municipality_safe_name);

-- ---------------------------------------------------------------------------
-- updated_at, owned by the database
-- ---------------------------------------------------------------------------
-- Stamps now() unless the statement set updated_at itself, so the data
-- migration can carry Supabase's timestamps across without the trigger
-- overwriting them, while ordinary writers get a value they cannot forget.

CREATE FUNCTION set_updated_at() RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
  IF NEW.updated_at IS NOT DISTINCT FROM OLD.updated_at THEN
    NEW.updated_at := now();
  END IF;
  RETURN NEW;
END;
$$;

CREATE TRIGGER proposals_set_updated_at
  BEFORE UPDATE ON proposals
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER proposal_enrichment_set_updated_at
  BEFORE UPDATE ON proposal_enrichment
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER amne_shadow_evaluations_set_updated_at
  BEFORE UPDATE ON amne_shadow_evaluations
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ---------------------------------------------------------------------------
-- proposals_public — the visitor view (ADR 0005, 0008, 0009)
-- ---------------------------------------------------------------------------
--
-- Composes the three ownership groups and computes Status on read. It returns
-- only rows a visitor may see, so the omitted Status values cannot leak through
-- a forgotten filter — including through a deep link, which finds nothing.
--
-- Field names are unchanged from what the public API returns today, minus
-- `progress_num`. `public_summary` is exposed because toPublicProposal folds it
-- into `summary` and then strips it; embeddings and summary provenance are not,
-- so a visitor read never drags a 1536-dimension vector across the wire.
--
-- Status resolution, in order:
--
--   1. Delisted (ADR 0002 as amended by 0008), and it wins outright. ADR 0002's
--      "leftover Status already other, keep existing Status" branch is carried
--      by reconcile declining to set delisted_at at all, not by weighing the
--      mapping against it here — see the column comment on
--      proposal_enrichment.delisted_at. Recomputing that precedence on read
--      would let a later mapping edit republish a delisted Förslag.
--   2. Still open for voting, and the Kommun has said nothing: Röstning pågår,
--      read from source-owned `voting_active`. **See ADR 0011**, which records
--      why this amends ADR 0009, why it is narrower than the same rule in
--      etl/transform/decision_mapping.py, and what removing it would cost.
--   3. The Kommun's raw label, through decision_mappings. One row per label per
--      Kommun; an operator's remap takes effect on the next read (ADR 0009).
--
-- Visibility, deliberately keeping two cases apart that today are conflated:
--
--   * raw_decision IS NULL — the Kommun has said nothing yet. No Status, and
--     the Förslag stays visible.
--   * raw_decision present but unmapped — we do not know what the Kommun meant.
--     Fails closed: no Status and the Förslag is omitted, because its real
--     Status may be one ADR 0005 forbids showing.

CREATE VIEW proposals_public AS
WITH resolved AS (
  SELECT
    p.id,
    p.municipality_safe_name,
    p.matter_id,
    p.title,
    p.description,
    p.summary,
    p.concerns,
    p.send_to,
    p.end_date,
    p.votes,
    p.raw_decision,
    p.voting_active,
    p.updated_at,
    p.rostlank,
    p.files,
    e.amne,
    e.public_summary,
    CASE
      WHEN e.delisted_at IS NOT NULL
        THEN 'Ej längre listad'
      WHEN p.raw_decision IS NULL AND p.voting_active
        THEN 'Röstning pågår'
      ELSE m.standardized_decision
    END AS standardized_decision
  FROM proposals p
  LEFT JOIN proposal_enrichment e
    ON e.municipality_safe_name = p.municipality_safe_name
   AND e.matter_id = p.matter_id
  LEFT JOIN decision_mappings m
    ON m.municipality_safe_name = p.municipality_safe_name
   AND m.raw_decision = p.raw_decision
)
SELECT
  id,
  municipality_safe_name,
  matter_id,
  title,
  description,
  summary,
  concerns,
  send_to,
  end_date,
  votes,
  raw_decision,
  standardized_decision,
  voting_active,
  updated_at,
  rostlank,
  amne,
  public_summary,
  files
FROM resolved
WHERE
  -- The Kommun has said nothing yet: no Status, still visible.
  (standardized_decision IS NULL AND raw_decision IS NULL)
  -- Or a Status that is not one ADR 0005 keeps off every visitor surface.
  OR standardized_decision IN (
       'Utreds ej, för få röster',
       'Genomförs ej',
       'Utredning pågår',
       'Beslut fattat',
       'Röstning pågår',
       'Genomförs'
     );
