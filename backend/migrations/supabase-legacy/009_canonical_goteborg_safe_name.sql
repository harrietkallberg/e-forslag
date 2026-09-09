-- Canonical Göteborg safe_name: goteborg-1480 everywhere (#41).
-- Do not rename away from this id: Ämne mirror/promote/exemplars key on it.

-- decision_mappings may FK municipalities(safe_name). Drop that so we can
-- rename the parent and move children in one migration.
ALTER TABLE decision_mappings
  DROP CONSTRAINT IF EXISTS decision_mappings_municipality_safe_name_fkey;

UPDATE municipalities
SET safe_name = 'goteborg-1480'
WHERE safe_name = 'goteborg'
  AND NOT EXISTS (
    SELECT 1
    FROM municipalities canonical
    WHERE canonical.safe_name = 'goteborg-1480'
  );

UPDATE proposals p
SET municipality_safe_name = 'goteborg-1480'
WHERE municipality_safe_name = 'goteborg'
  AND NOT EXISTS (
    SELECT 1
    FROM proposals canonical
    WHERE canonical.municipality_safe_name = 'goteborg-1480'
      AND canonical.matter_id = p.matter_id
  );

DELETE FROM proposals
WHERE municipality_safe_name = 'goteborg';

UPDATE decision_mappings d
SET municipality_safe_name = 'goteborg-1480'
WHERE municipality_safe_name = 'goteborg'
  AND NOT EXISTS (
    SELECT 1
    FROM decision_mappings canonical
    WHERE canonical.municipality_safe_name = 'goteborg-1480'
      AND canonical.raw_decision = d.raw_decision
  );

DELETE FROM decision_mappings
WHERE municipality_safe_name = 'goteborg';

UPDATE efterfragan e
SET municipality_safe_name = 'goteborg-1480'
WHERE municipality_safe_name = 'goteborg'
  AND NOT EXISTS (
    SELECT 1
    FROM efterfragan canonical
    WHERE canonical.municipality_safe_name = 'goteborg-1480'
      AND canonical.client_token = e.client_token
  );

DELETE FROM efterfragan
WHERE municipality_safe_name = 'goteborg';

DELETE FROM municipalities
WHERE safe_name = 'goteborg';

DO $$
BEGIN
  IF to_regclass('public.user_proposals') IS NOT NULL THEN
    UPDATE user_proposals
    SET municipality = 'goteborg-1480'
    WHERE municipality = 'goteborg';

    ALTER TABLE user_proposals
      ALTER COLUMN municipality SET DEFAULT 'goteborg-1480';
  END IF;
END $$;
