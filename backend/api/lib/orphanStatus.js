/**
 * Orphan status resolution — mirrors etl/transform/decision_mapping.py (ADR 0002).
 *
 * Delisting is a timestamp now, not a string overwrite. `standardized_decision`
 * no longer exists on `proposals`; `proposals_public` resolves *Ej längre
 * listad* from `proposal_enrichment.delisted_at` (ADR 0008), and setting that
 * timestamp is what stamping an orphan means here.
 *
 * The determination lives in the write, not in a later read: ADR 0002's other
 * branch — leftover Status already Avslutat, keep it — is expressed by *not*
 * setting `delisted_at` at all. An operator who maps the Kommun's raw label
 * afterwards must not republish a Förslag reconcile took down, and only the
 * write can carry that distinction.
 */

export const ORPHAN_RAW_DECISION = 'Ej längre listad'

/**
 * Leftover Status, as `proposals_public` computes it (ADR 0009/0011).
 * @param {Record<string, unknown>} row
 */
export function hasLeftoverStatus(row) {
  const leftover = row.standardized_decision
  return leftover != null && leftover !== '' && leftover !== 'Röstning pågår'
}

/**
 * @param {Record<string, unknown>} existingRow a `proposals_public` row
 * @param {Record<string, unknown>} orphanFallback
 * @param {{ now?: () => Date }} [clock]
 */
export function orphanPatchForRow(
  existingRow,
  orphanFallback,
  { now = () => new Date() } = {},
) {
  /** @type {Record<string, unknown>} */
  const patch = {}
  if (!existingRow.raw_decision) {
    patch.raw_decision = ORPHAN_RAW_DECISION
  }
  if (!hasLeftoverStatus(existingRow)) {
    patch.delisted_at = now().toISOString()
  }
  return patch
}
