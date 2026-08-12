/**
 * Orphan status resolution — mirrors etl/transform/decision_mapping.py (ADR 0002).
 */

export const ORPHAN_RAW_DECISION = 'Ej längre listad'

/**
 * @param {Record<string, unknown>} row
 */
export function hasLeftoverStatus(row) {
  return row.standardized_decision != null || row.progress_num != null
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
    if ('standardized_decision' in orphanFallback) {
      patch.standardized_decision = orphanFallback.standardized_decision
    }
    if ('progress_num' in orphanFallback) {
      patch.progress_num = orphanFallback.progress_num
    }
  }
  return patch
}
