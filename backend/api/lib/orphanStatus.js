/**
 * Orphan status resolution — mirrors etl/transform/decision_mapping.py (ADR 0002).
 */

export const ORPHAN_RAW_DECISION = 'Ej längre listad'

/**
 * Leftover Status is standardized_decision only — not progress_num (ADR 0002).
 * @param {Record<string, unknown>} row
 */
export function hasLeftoverStatus(row) {
  const leftover = row.standardized_decision
  return leftover != null && leftover !== '' && leftover !== 'Röstning pågår'
}

/**
 * @param {Record<string, unknown>} existingRow
 * @param {Record<string, unknown>} orphanFallback
 */
export function orphanPatchForRow(existingRow, orphanFallback) {
  /** @type {Record<string, unknown>} */
  const patch = {}
  if (!existingRow.raw_decision) {
    patch.raw_decision = ORPHAN_RAW_DECISION
  }
  if (!hasLeftoverStatus(existingRow)) {
    patch.standardized_decision = ORPHAN_RAW_DECISION
  }
  return patch
}
