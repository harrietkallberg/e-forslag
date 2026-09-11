-- Förslagstyp annotations: the operator's own blind answer to "what kind of
-- submission is this Förslag, really?", one row per answer (Phase C of
-- docs/specs/status-and-utfall/README.md; CONTEXT.md, Förslagstyp).
--
-- Kommuner's systems take in E-förslag, Synpunkter, Felanmälningar and Frågor
-- through the same door, and some say so in a raw label ("hanteras som en
-- fråga, synpunkt eller felanmälan"). Whether a Synpunkt or a Felanmälan
-- should be hidden, badged or filtered is a product decision that waits on how
-- common they are, and these rows are how that gets measured. Nothing reads
-- them to change a Förslag and no visitor surface shows them; the analysis
-- happens afterwards, in SQL or a script.
--
-- This is its own table rather than a second vocabulary in amne_annotations:
-- Förslagstyp and Ämne are separate axes, answered in separate queues with
-- separate orders, and a Förslag skipped in one is not skipped in the other.
-- Sharing a table would make every query on either filter on which question
-- a row answers, and make "does this Förslag have an answer yet?" wrong the
-- moment one forgot to.
--
-- Otherwise it mirrors amne_annotations (0004), for the same reasons:
--
-- One row per *answer*, not per Förslag. About one served card in twenty is a
-- re-check of a Förslag labelled long ago, and the disagreement between the
-- two rows is how the operator's own consistency is measured — so there is no
-- UNIQUE on the Förslag, and a re-check never overwrites.
--
-- The Förslag is referenced by its natural key, as proposal_enrichment does,
-- and not foreign-keyed to proposals: a re-ingest must not be able to cascade
-- away days of a person's work. A row whose Förslag later leaves `proposals`
-- is inert. The card on the wire is identified by `proposals.id` instead — the
-- safe name reads `goteborg-1480` and would unblind it — and the API resolves
-- one to the other before writing.
--
-- `shown_title`/`shown_text` are what the card actually displayed, echoed back
-- by the client. Descriptions change after the fact; a label is a judgement on
-- a particular text, and must stay tied to it.
--
-- `is_recheck` is decided by the server when the answer arrives (an earlier
-- `labelled` row for the same Förslag exists), never sent by the client: a
-- re-check is indistinguishable from a new card everywhere the operator could
-- see it, so the client does not know.
--
-- `id` orders the answers. Undo removes the highest id, and "answered at least
-- 50 answers ago" counts rows by id; `created_at` is for the analysis, and two
-- answers inside one clock tick must still have an order.

CREATE TABLE forslagstyp_annotations (
  id                     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  municipality_safe_name TEXT NOT NULL,
  matter_id              TEXT NOT NULL,

  outcome                TEXT NOT NULL
                           CHECK (outcome IN ('labelled', 'skipped')),

  -- The four Förslagstyper, spelled as CONTEXT.md spells them. A CHECK rather
  -- than a vocabulary table: the set is closed by definition, and the API
  -- offers exactly these four on keys 1–4. There is no "none of these": a card
  -- that fits none is skipped, with a note, and a skip is not a label and must
  -- never be counted as one — so the pairing is a constraint, not a
  -- convention.
  label                  TEXT
                           CHECK (label IN ('E-förslag', 'Synpunkt', 'Felanmälan', 'Fråga')),
  CONSTRAINT forslagstyp_annotations_label_iff_labelled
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
CREATE INDEX idx_forslagstyp_annotations_proposal
  ON forslagstyp_annotations (municipality_safe_name, matter_id);
