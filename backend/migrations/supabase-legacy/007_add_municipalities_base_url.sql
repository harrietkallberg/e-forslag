-- Standard-provider portal root used to attach Röstlänk at sync
-- (`{base_url}/show/{matter_id}`). Live Supabase already has this column;
-- this migration makes a DB created from committed schema match that shape
-- so GET /api/admin/municipalities can select it.

ALTER TABLE municipalities
  ADD COLUMN IF NOT EXISTS base_url TEXT;
