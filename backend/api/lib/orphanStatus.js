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
 * The patch for a true orphan — in neither feed, nor this run's payload.
 *
 * **ADR 0002's `raw_decision` sentinel is no longer written.** It existed
 * because there was nowhere else to record the determination; `delisted_at` is
 * that place now, and ADR 0008 makes `raw_decision` source-owned — it mirrors
 * what the Kommun published, and no Kommun published `Ej längre listad`.
 * Writing it also made the determination self-sealing: a Kommun with no mapping
 * for the sentinel would find its own delisted Förslag unreadable on the next
 * run (see `visitor_visible` in adminSync.js), so reconcile could never revise
 * itself. Rows migrated from Supabase keep the sentinel they arrived with;
 * `ORPHAN_RAW_DECISION` stays exported because `opsDecisionMappings.js` still
 * protects their mapping row.
 *
 * Mirrors `etl.transform.decision_mapping.orphan_patch_for_row`.
 *
 * @param {Record<string, unknown>} existingRow a `proposals_public` row
 * @param {{ now?: () => Date }} [clock]
 */
export function orphanPatchForRow(existingRow, { now = () => new Date() } = {}) {
  if (hasLeftoverStatus(existingRow)) return {}
  return { delisted_at: now().toISOString() }
}
