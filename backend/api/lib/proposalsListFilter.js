/**
 * Decide whether the proposals list should restrict to Aktiva only.
 * Default: Aktiva. Opt in to Avslutade via include_avslutade.
 */
export function votingActiveOnly(query = {}) {
  const raw = query.include_avslutade
  const includeAvslutade = raw === true || raw === 'true' || raw === '1'
  return !includeAvslutade
}
