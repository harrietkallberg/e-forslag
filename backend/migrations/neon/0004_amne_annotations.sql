-- Ämnesannotering: the operator's own blind answer to "which Ämne is this
-- Förslag about?", one row per answer (Phase 0 of the Ämne redesign,
-- docs/specs/amne-redesign/phase-0-annotation-page.md).
--
-- Göteborg's Gäller labels turned out too noisy to be the answer key, so
-- nobody yet knows how reliable either they or Mitt Förslag's assigned Ämne
-- are. These rows are the reference both are judged against. Nothing reads
-- them to set an Ämne and no visitor surface ever shows them (CONTEXT.md,
-- Ämnesannotering); the analysis happens afterwards, in SQL or a script.
--
-- One row per *answer*, not per Förslag. About one served card in twenty is a
-- re-check of a Förslag labelled long ago, and the disagreement between the
-- two rows is exactly how the operator's own consistency is measured — so
-- there is no UNIQUE on the Förslag, and a re-check never overwrites.
--
-- The Förslag is referenced by its natural key, as proposal_enrichment does,
-- and for the same reason it is not foreign-keyed to proposals: a re-ingest
-- must not be able to cascade away derived data, and an annotation is days of
-- a person's work. A row whose Förslag later leaves `proposals` is inert.
-- The card on the wire is identified by `proposals.id` instead — the safe
-- name reads `goteborg-1480` and would unblind it — and the API resolves one
-- to the other before writing.
--
-- `shown_title`/`shown_text` are what the card actually displayed, echoed back
-- by the client. Descriptions change after the fact; a label is a judgement on
-- a particular text, and must stay tied to it rather than to whatever the
-- Förslag says by the time anyone analyses it.
--
-- `is_recheck` is decided by the server when the answer arrives (an earlier
-- `labelled` row for the same Förslag exists), never sent by the client: a
-- re-check is indistinguishable from a new card everywhere the operator could
-- see it, so the client does not know.
--
-- `id` orders the answers. Undo removes the highest id, and "labelled at least
-- 50 answers ago" counts rows by id; `created_at` is for the analysis, and two
-- answers inside one clock tick must still have an order.

CREATE TABLE amne_annotations (
  id                     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  municipality_safe_name TEXT NOT NULL,
  matter_id              TEXT NOT NULL,

  outcome                TEXT NOT NULL
                           CHECK (outcome IN ('labelled', 'skipped')),

  -- One of the Ämne vocabulary, Övrigt/Annat included: here it means "fits
  -- nowhere", which is an answer. A skip is recorded too, but it is not a
  -- label and must never be counted as one, so the pairing is a constraint
  -- rather than a convention.
  label                  TEXT REFERENCES amnen (label),
  CONSTRAINT amne_annotations_label_iff_labelled
    CHECK ((outcome = 'labelled') = (label IS NOT NULL)),

  unsure                 BOOLEAN NOT NULL DEFAULT false,
  note                   TEXT,
  is_recheck             BOOLEAN NOT NULL DEFAULT false,

  shown_title            TEXT NOT NULL,
  shown_text             TEXT NOT NULL,

  created_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- The queue asks "does this Förslag have any answer yet?" for every Förslag in
-- proposals_public on every card; without this that is a scan per row.
CREATE INDEX idx_amne_annotations_proposal
  ON amne_annotations (municipality_safe_name, matter_id);
