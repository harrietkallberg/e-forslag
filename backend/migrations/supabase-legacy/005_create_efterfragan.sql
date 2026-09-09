-- Efterfrågan: distinct anonymous client tokens that set a non-Ansluten
-- Kommun as Hemkommun. Outreach signal only — not verified citizens.
CREATE TABLE IF NOT EXISTS efterfragan (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  client_token TEXT NOT NULL,
  municipality_safe_name TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (client_token, municipality_safe_name)
);

CREATE INDEX IF NOT EXISTS idx_efterfragan_municipality
  ON efterfragan (municipality_safe_name);

-- Lock down from anon/authenticated. The Node API uses the service role
-- key, which bypasses RLS; no public policies on purpose (tokens stay private).
ALTER TABLE efterfragan ENABLE ROW LEVEL SECURITY;
