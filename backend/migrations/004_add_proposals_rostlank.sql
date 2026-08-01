-- Persist Röstlänk on each Förslag (standard show/matter URL at aggregation).
ALTER TABLE proposals
  ADD COLUMN IF NOT EXISTS rostlank TEXT;
