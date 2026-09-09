/**
 * The visitor proposals list, as SQL.
 *
 * Per-Förslag visibility is no longer this module's job. `proposals_public`
 * returns only rows a visitor may see (ADR 0009 as amended by ADR 0011), so
 * the omitted Status values cannot leak through a forgotten filter here —
 * including through a deep link, which finds nothing.
 *
 * What the view cannot decide is whether the *Kommun* should be on a visitor
 * surface at all. It resolves Status per Förslag and knows nothing of
 * `in_system`, and it must stay that way: `connectKommunStore` estimates a
 * Tröskel from the same view, for a Kommun that is by definition not yet
 * Ansluten. So Ansluten is enforced here, in the join — a **staged kommun**'s
 * Förslag are mirrored while an operator decides (ADR 0010) and must reach no
 * visitor surface until someone confirms it. The join is unconditional; there
 * is no request shape that drops it.
 *
 * What is left is the two filters the request itself asks for: Aktiva-only by
 * default, and one Kommun.
 */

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
    conditions.push('p.voting_active')
  }
  if (municipalitySafeName) {
    values.push(municipalitySafeName)
    conditions.push(`p.municipality_safe_name = $${values.length}`)
  }

  // `p.*` and not `*`: the join must not widen the visitor payload.
  let text =
    `SELECT p.* FROM proposals_public p` +
    ` JOIN municipalities m ON m.safe_name = p.municipality_safe_name AND m.in_system`
  if (conditions.length > 0) {
    text += ` WHERE ${conditions.join(' AND ')}`
  }
  if (limit != null && limit > 0) {
    values.push(limit)
    text += ` LIMIT $${values.length}`
  }

  return { text, values }
}
