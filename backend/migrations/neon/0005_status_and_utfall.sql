-- Status and Utfall become separate axes (ADR 0015, amending ADR 0005).
--
-- The raw labels Kommuner publish carry two facts: where a Förslag is in the
-- process, and what was decided. ADR 0005 forced both onto one set of eight
-- Statusar, so "Genomförs delvis" read as a full Genomförs, a label that only
-- says "closed" had to pretend to know the outcome, and Karlshamn's "Antaget
-- av nämnd" sat on Genomförs ej beside its own "Avslaget av nämnd".
--
-- One `decision_mappings` row still carries a raw label's whole meaning,
-- because one label is one signal from the Kommun: a Status, and now an
-- optional Utfall beside it. Both are read through the same join in
-- `proposals_public`, so ADR 0009's mechanics are unchanged — a remap takes
-- effect on the next read, and an unmapped label still fails closed.

-- 1. The Utfall column, nullable. NULL is the honest value for every existing
--    row that is not rewritten below: no label outside ADR 0015's table
--    states an outcome, and inferring one the Kommun did not state is exactly
--    what CONTEXT.md forbids (Beslut fattat).
ALTER TABLE decision_mappings
  ADD COLUMN utfall TEXT,
  -- Closed, like the Status set: extended by a product decision with a
  -- migration and a colour, never from ops (ADR 0015).
  ADD CONSTRAINT decision_mappings_national_utfall CHECK (
    utfall IN (
      'Genomförs',
      'Genomförs delvis',
      'Tas med i framtida planering',
      'Genomförs ej'
    )
  ),
  -- An Utfall says what was decided, so it only exists once a decision does.
  -- Every existing row has a NULL utfall here, so this holds from the moment
  -- it is added.
  ADD CONSTRAINT decision_mappings_utfall_only_with_beslut_fattat CHECK (
    utfall IS NULL OR standardized_decision = 'Beslut fattat'
  );

-- 2. Rewrite the 27 rows ADR 0015 names: every mapping that targets the old
--    Genomförs or Genomförs ej becomes Status Beslut fattat plus the Utfall
--    the ADR decided for its label — 21 labels, 566 Förslag at the time of
--    writing. Four of them change meaning, not just place: two labels that
--    only partly implement, two that defer to future planning, and Karlshamn's
--    "Antaget av nämnd", which was mapped to Genomförs ej by mistake.
--
--    It happens here, in the same transaction as the narrower constraint,
--    because Status is a join (ADR 0009): a row left on a value that no longer
--    exists would not merely look wrong, it would be refused by step 3, and a
--    row removed instead would hide its Förslag from every visitor surface.
--
--    Each row is matched on the Status the ADR saw as well as its key. A row
--    remapped since then carries someone's newer judgement, and the Utfall
--    below was decided against the old one; better to stop than to overwrite.
CREATE TEMP TABLE adr_0015_rewrite (
  municipality_safe_name TEXT NOT NULL,
  raw_decision           TEXT NOT NULL,
  status_today           TEXT NOT NULL,
  utfall                 TEXT NOT NULL,
  PRIMARY KEY (municipality_safe_name, raw_decision)
) ON COMMIT DROP;

INSERT INTO adr_0015_rewrite
  (municipality_safe_name, raw_decision, status_today, utfall)
VALUES
  -- Changes of meaning.
  ('goteborg-1480',     'Genomförs delvis',                     'Genomförs',    'Genomförs delvis'),
  ('sundsvall-2281',    'Genomförs delvis',                     'Genomförs',    'Genomförs delvis'),
  ('kristinehamn-1781', 'Genomförs delvis - beslutat av nämnd', 'Genomförs',    'Genomförs delvis'),
  ('goteborg-1480',     'Tas med i framtida planering',         'Genomförs',    'Tas med i framtida planering'),
  ('sundsvall-2281',    'Tas med i framtida planering',         'Genomförs',    'Tas med i framtida planering'),
  ('goteborg-1480',     'Genomförs inte just nu men tas vidare som underlag till nämndens kommande budgetplanering',
                                                                'Genomförs ej', 'Tas med i framtida planering'),
  ('karlshamn-1082',    'Antaget av nämnd',                     'Genomförs ej', 'Genomförs'),
  -- Moves only: the same outcome, now on the axis it belongs to.
  ('goteborg-1480',     'Genomförs fullt ut',                   'Genomförs',    'Genomförs'),
  ('falun-2080',        'Godkänd',                              'Genomförs',    'Genomförs'),
  ('karlskoga-1883',    'Genomförs',                            'Genomförs',    'Genomförs'),
  ('sundsvall-2281',    'Genomförs',                            'Genomförs',    'Genomförs'),
  ('kristinehamn-1781', 'Genomförs - beslutat av nämnd',        'Genomförs',    'Genomförs'),
  ('kungsor-1960',      'Direkt verkställt',                    'Genomförs',    'Genomförs'),
  ('lerum-1441',        'Avslutat - Bifalles',                  'Genomförs',    'Genomförs'),
  ('goteborg-1480',     'Redan omhändertaget',                  'Genomförs',    'Genomförs'),
  ('kungsor-1960',      'Arkiverat - Beviljat',                 'Genomförs',    'Genomförs'),
  ('pitea-2581',        'Bifall',                               'Genomförs',    'Genomförs'),
  ('goteborg-1480',     'Genomförs ej',                         'Genomförs ej', 'Genomförs ej'),
  ('sundsvall-2281',    'Genomförs ej',                         'Genomförs ej', 'Genomförs ej'),
  ('goteborg-1480',     'Genomförs inte',                       'Genomförs ej', 'Genomförs ej'),
  ('are-2321',          'Avslag',                               'Genomförs ej', 'Genomförs ej'),
  ('falun-2080',        'Avslag',                               'Genomförs ej', 'Genomförs ej'),
  ('pitea-2581',        'Avslag',                               'Genomförs ej', 'Genomförs ej'),
  ('karlshamn-1082',    'Avslaget av nämnd',                    'Genomförs ej', 'Genomförs ej'),
  ('kristinehamn-1781', 'Genomförs ej - beslutat av nämnd',     'Genomförs ej', 'Genomförs ej'),
  ('lerum-1441',        'Avslutat - Avslag',                    'Genomförs ej', 'Genomförs ej'),
  ('kungsor-1960',      'Arkiverat - Avslag',                   'Genomförs ej', 'Genomförs ej');

DO $$
DECLARE
  problem TEXT;
BEGIN
  -- A truly fresh database — no mappings and no Förslag, like the throwaway
  -- schema every SQL test builds from this series — has nothing to rewrite
  -- and nothing that could drop out of sight. Anything holding either is held
  -- to the whole table: a database whose mappings are gone but whose Förslag
  -- remain is exactly the one that must not be told all is well.
  IF NOT EXISTS (SELECT 1 FROM decision_mappings)
     AND NOT EXISTS (SELECT 1 FROM proposals) THEN
    RETURN;
  END IF;

  SELECT string_agg(
           format('%s %L (expected on %L)', r.municipality_safe_name, r.raw_decision, r.status_today),
           '; ' ORDER BY r.municipality_safe_name, r.raw_decision)
    INTO problem
    FROM adr_0015_rewrite r
    LEFT JOIN decision_mappings m
      ON m.municipality_safe_name = r.municipality_safe_name
     AND m.raw_decision = r.raw_decision
     AND m.standardized_decision = r.status_today
   WHERE m.id IS NULL;
  IF problem IS NOT NULL THEN
    RAISE EXCEPTION
      'ADR 0015 names mapping rows that are missing or no longer on the Status it saw: %. '
      'Nothing was changed. Decide their Utfall and amend the table before applying 0005.',
      problem;
  END IF;

  UPDATE decision_mappings m
     SET standardized_decision = 'Beslut fattat',
         utfall = r.utfall
    FROM adr_0015_rewrite r
   WHERE m.municipality_safe_name = r.municipality_safe_name
     AND m.raw_decision = r.raw_decision;

  -- Step 3 would refuse these anyway, but with a constraint name instead of
  -- the rows. Name them: each needs a human to say what the Kommun decided.
  SELECT string_agg(
           format('%s %L (%s)', municipality_safe_name, raw_decision, standardized_decision),
           '; ' ORDER BY municipality_safe_name, raw_decision)
    INTO problem
    FROM decision_mappings
   WHERE standardized_decision IN ('Genomförs', 'Genomförs ej');
  IF problem IS NOT NULL THEN
    RAISE EXCEPTION
      'Mapping rows ADR 0015 does not name still target Genomförs or Genomförs ej, '
      'which are no longer Statusar: %. Nothing was changed.',
      problem;
  END IF;
END
$$;

-- 3. The Status set narrows to six. Genomförs and Genomförs ej are Utfall now
--    (ADR 0015); the old constraint is dropped only after step 2 has moved
--    every row off them, so there is no moment in this transaction where a
--    row holds a value neither the old nor the new constraint allows.
ALTER TABLE decision_mappings
  DROP CONSTRAINT decision_mappings_national_status,
  ADD CONSTRAINT decision_mappings_national_status CHECK (
    standardized_decision IN (
      'Röstning pågår',
      'Utredning pågår',
      'Beslut fattat',
      'Utreds ej, för få röster',
      'Avvisat utan publicering',
      'Ej längre listad'
    )
  );

-- 4. `proposals_public` exposes the Utfall, through the same
--    `decision_mappings` row it already joins for Status (ADR 0015 keeps ADR
--    0009's mechanics). Visitors see one chip — the Utfall when there is one,
--    else the Status — and that choice is the frontend's; the view just hands
--    over both.
--
--    Status resolution is unchanged; see 0001 for the reasoning behind each
--    step. The Utfall follows it: delisting wins outright, so a delisted
--    Förslag carries no Utfall even when its label names one, and a Förslag
--    still open with no raw label has no mapping row to carry one.
--
--    `utfall` is appended last because CREATE OR REPLACE VIEW can only add
--    columns at the end; the visitor API returns `p.*`, so field order is not
--    part of its contract, and every existing field keeps its name.
--
--    The visible Statusar lose Genomförs and Genomförs ej, which no row can
--    hold any more. The two hidden Statusar are still the only ones withheld.
CREATE OR REPLACE VIEW proposals_public AS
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
    END AS standardized_decision,
    CASE
      WHEN e.delisted_at IS NOT NULL
        THEN NULL
      ELSE m.utfall
    END AS utfall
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
  files,
  utfall
FROM resolved
WHERE
  -- The Kommun has said nothing yet: no Status, still visible.
  (standardized_decision IS NULL AND raw_decision IS NULL)
  -- Or a Status that is not one ADR 0005 keeps off every visitor surface.
  OR standardized_decision IN (
       'Röstning pågår',
       'Utredning pågår',
       'Beslut fattat',
       'Utreds ej, för få röster'
     );
