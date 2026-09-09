/**
 * The visitor proposals list, as SQL.
 *
 * Visibility is no longer this module's job. `proposals_public` returns only
 * rows a visitor may see (ADR 0009 as amended by ADR 0011), so the omitted
 * Status values cannot leak through a forgotten filter here — including
 * through a deep link, which finds nothing. What is left is the two filters
 * the request itself asks for: Aktiva-only by default, and one Kommun.
 */

export const PROPOSALS_PUBLIC_VIEW = 'proposals_public'

/**
 * Decide whether the proposals list should restrict to Aktiva only.
 * Default: Aktiva. Opt in to Avslutade via include_avslutade.
 */
export function votingActiveOnly(query = {}) {
  const raw = query.include_avslutade
  const includeAvslutade = raw === true || raw === 'true' || raw === '1'
  return !includeAvslutade
}

/**
 * @param {{ include_avslutade?: unknown }} [query] the request query string
 * @param {{ municipalitySafeName?: string, limit?: number }} [options]
 *   `municipalitySafeName` is already canonicalised by the caller (#41).
 * @returns {{ text: string, values: unknown[] }}
 */
export function buildProposalsListQuery(query = {}, options = {}) {
  const { municipalitySafeName, limit } = options
  const conditions = []
  const values = []

  if (votingActiveOnly(query)) {
    conditions.push('voting_active')
  }
  if (municipalitySafeName) {
    values.push(municipalitySafeName)
    conditions.push(`municipality_safe_name = $${values.length}`)
  }

  let text = `SELECT * FROM ${PROPOSALS_PUBLIC_VIEW}`
  if (conditions.length > 0) {
    text += ` WHERE ${conditions.join(' AND ')}`
  }
  if (limit != null && limit > 0) {
    values.push(limit)
    text += ` LIMIT $${values.length}`
  }

  return { text, values }
}
