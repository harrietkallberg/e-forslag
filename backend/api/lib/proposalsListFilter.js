/**
 * Decide whether the proposals list should restrict to Aktiva only.
 * Default: Aktiva. Opt in to Avslutade via include_avslutade.
 */
export function votingActiveOnly(query = {}) {
  const raw = query.include_avslutade
  const includeAvslutade = raw === true || raw === 'true' || raw === '1'
  return !includeAvslutade
}

/** Status values omitted from all visitor surfaces (ADR 0005). */
const OMITTED_FROM_VISITOR = new Set([
  'Avvisat utan publicering',
  'Ej längre listad',
])

/**
 * Drop Förslag whose Status must not appear on visitor surfaces,
 * including the public proposals API.
 */
export function visitorVisibleRows(rows = []) {
  return rows.filter((row) => !OMITTED_FROM_VISITOR.has(row.standardized_decision))
}
