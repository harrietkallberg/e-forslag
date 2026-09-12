-- "Behöver nytt värde": an operator can say that a raw label fits none of the
-- national values (Phase B of docs/specs/status-and-utfall/README.md, ADR 0015).
--
-- The ops page can never create a Status or an Utfall. Each value carries
-- product meaning — Röstning pågår decides Aktivt, the two hidden Statusar
-- decide visibility, every visible value needs a colour — so a new one comes by
-- a product decision with a migration, never from the browser (ADR 0015,
-- CONTEXT.md Status and Utfall). What the page *can* do is map the label to the
-- closest existing value and leave a note saying why that is not good enough.
-- The flagged rows are listed on the ops page so the gap becomes an issue.
--
-- Why one nullable column, and why here:
--
--   - Its presence *is* the flag. A boolean beside a note would be two facts
--     that can disagree: a flag with no note tells whoever files the issue
--     nothing, and a note with no flag is a comment nobody is asked to act on.
--     NULL means not flagged; clearing the flag clears the note with it.
--   - It lives on the `decision_mappings` row because it is a remark about
--     that row — "this label is mapped to the closest value, and it is not
--     right". A label nobody has mapped has no row, and flagging it means
--     mapping it first, which is exactly what the spec asks for. It also means
--     the off-platform backup, which already exports the whole row
--     (`backend/scripts/backup_decision_mappings.py`, ADR 0009), carries the
--     note, so a restore is lossless.
--   - It changes nothing a visitor sees. `proposals_public` selects Status and
--     Utfall from this row by name and never this column; the view is not
--     touched here, and neither is any existing row.
--
-- Additive only: every existing row reads NULL, i.e. not flagged. The CHECK
-- refuses a blank note, since a flag whose note says nothing is the same
-- useless flag as a boolean on its own; the ops API refuses it first, with a
-- message instead of a constraint name.
ALTER TABLE decision_mappings
  ADD COLUMN needs_new_value_note TEXT,
  ADD CONSTRAINT decision_mappings_needs_new_value_note_not_blank CHECK (
    needs_new_value_note IS NULL OR btrim(needs_new_value_note) <> ''
  );
