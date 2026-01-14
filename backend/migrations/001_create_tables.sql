-- Create liked_proposals table
CREATE TABLE IF NOT EXISTS liked_proposals (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id TEXT NOT NULL,
  proposal_id TEXT NOT NULL,
  municipality TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(user_id, proposal_id, municipality)
);

-- Create user_proposals table
CREATE TABLE IF NOT EXISTS user_proposals (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id TEXT NOT NULL,
  title TEXT NOT NULL,
  summary TEXT NOT NULL,
  municipality TEXT NOT NULL DEFAULT 'goteborg',
  status TEXT NOT NULL DEFAULT 'pending',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Create indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_liked_proposals_user_id ON liked_proposals(user_id);
CREATE INDEX IF NOT EXISTS idx_liked_proposals_proposal_id ON liked_proposals(proposal_id);
CREATE INDEX IF NOT EXISTS idx_user_proposals_user_id ON user_proposals(user_id);
CREATE INDEX IF NOT EXISTS idx_user_proposals_status ON user_proposals(status);

-- Create function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Create trigger to automatically update updated_at
CREATE TRIGGER update_user_proposals_updated_at
  BEFORE UPDATE ON user_proposals
  FOR EACH ROW
  EXECUTE FUNCTION update_updated_at_column();

