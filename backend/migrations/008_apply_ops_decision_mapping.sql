-- Atomic mapping write + Förslag reapplication for ops PUT
-- /api/admin/decision-mappings/:municipalitySafeName.
-- One transaction so a mapping cannot persist without updating matching proposals.

CREATE OR REPLACE FUNCTION apply_ops_decision_mapping(
  p_municipality_safe_name text,
  p_raw_decision text,
  p_standardized_decision text,
  p_progress_num int
) RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  INSERT INTO decision_mappings (
    municipality_safe_name,
    raw_decision,
    standardized_decision,
    progress_num
  )
  VALUES (
    p_municipality_safe_name,
    p_raw_decision,
    p_standardized_decision,
    p_progress_num
  )
  ON CONFLICT (municipality_safe_name, raw_decision)
  DO UPDATE SET
    standardized_decision = EXCLUDED.standardized_decision,
    progress_num = EXCLUDED.progress_num;

  UPDATE proposals
  SET
    standardized_decision = p_standardized_decision,
    progress_num = p_progress_num
  WHERE municipality_safe_name = p_municipality_safe_name
    AND raw_decision = p_raw_decision;
END;
$$;

REVOKE ALL ON FUNCTION apply_ops_decision_mapping(text, text, text, int) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION apply_ops_decision_mapping(text, text, text, int) TO service_role;
