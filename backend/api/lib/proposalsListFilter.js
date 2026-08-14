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
const OMITTED_FROM_VISITOR = [
  'Avvisat utan publicering',
  'Ej längre listad',
]
const OMITTED_FROM_VISITOR_SET = new Set(OMITTED_FROM_VISITOR)

/**
 * PostgREST clause: keep null Status; drop omitted visitor Status.
 * Apply on the query before limit so omitted rows do not consume slots.
 */
function visitorVisibleOrClause() {
  const quoted = OMITTED_FROM_VISITOR.map((value) => `"${value}"`).join(',')
  return `standardized_decision.is.null,standardized_decision.not.in.(${quoted})`
}

/** Exclude omitted Status at query time. Chain before .limit(). */
export function applyVisitorVisibleFilter(query) {
  return query.or(visitorVisibleOrClause())
}

/**
 * Drop Förslag whose Status must not appear on visitor surfaces,
 * including the public proposals API.
 */
export function visitorVisibleRows(rows = []) {
  return rows.filter((row) => !OMITTED_FROM_VISITOR_SET.has(row.standardized_decision))
}
