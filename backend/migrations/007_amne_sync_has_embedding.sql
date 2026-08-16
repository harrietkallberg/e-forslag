-- Ämne sync (#40): derived presence for sync-state reads, without transferring
-- vectors. PostgREST exposes this as a computed column (not included in
-- select(*)), so visitor/public proposal rows keep their existing shape.

CREATE OR REPLACE FUNCTION has_embedding(proposals)
RETURNS boolean
LANGUAGE sql
IMMUTABLE
SET search_path = public
AS $$
  SELECT COALESCE(cardinality($1.embedding), 0) > 0;
$$;
