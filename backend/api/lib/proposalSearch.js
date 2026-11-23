/**
 * Visitor search across every Ansluten kommun, Aktiva and Avslutade alike.
 *
 * Visibility is not decided here: `proposals_public` withholds what a visitor
 * may not see (ADR 0009), and the `in_system` join keeps staged Kommuner out
 * (ADR 0006), exactly as in `proposalsListFilter`.
 *
 * Text and filters are each optional, but a request with neither asks for
 * nothing and gets nothing. Ämne is not a filter: nothing assigns it outside
 * Göteborg any more and existing values are frozen (ADR 0017).
 *
 * Results are ordered by how well the title matches, never by Utfall or votes:
 * ranking up what succeeded would skew what a visitor finds.
 */

import { canonicalMunicipalitySafeName } from './municipalitySafeName.js'

export const MIN_QUERY_LENGTH = 2
export const MAX_RESULTS = 50
const MAX_WORDS = 8
const MAX_QUERY_LENGTH = 200

// Only what the search page shows; descriptions are searched but not sent.
const COLUMNS = [
  'p.id',
  'p.title',
  'p.standardized_decision',
  'p.utfall',
  'p.voting_active',
  'p.rostlank',
  'm.proper_name AS municipality_name',
].join(', ')

// concat_ws skips NULLs, so a Förslag with no description is still searchable.
const HAYSTACK = `concat_ws(' ', p.title, p.summary, p.description, m.proper_name)`

/** A visitor's `%`, `_` and `\` are text to find, not LIKE wildcards. */
function likePattern(word) {
  return `%${word.replace(/[\\%_]/g, '\\$&')}%`
}

/** Trimmed query, or null when it is too short (or not one string) to search for. */
export function normalizeSearchQuery(raw) {
  if (typeof raw !== 'string') return null
  const q = raw.trim().slice(0, MAX_QUERY_LENGTH)
  return q.length >= MIN_QUERY_LENGTH ? q : null
}

/**
 * What a request asks for, or null when it has neither text nor a filter.
 *
 * @param {{ q?: unknown, kommun?: unknown, oppna?: unknown }} query
 */
export function parseSearchRequest(query = {}) {
  const q = normalizeSearchQuery(query.q)
  const kommun =
    typeof query.kommun === 'string' && query.kommun.trim()
      ? canonicalMunicipalitySafeName(query.kommun.trim())
      : null
  const oppna = query.oppna === '1'
  return q || kommun || oppna ? { q, kommun, oppna } : null
}

/**
 * Every word must occur somewhere in the title, text or Kommun name, so
 * "cykelbana falun" narrows rather than widens. Filters narrow further.
 *
 * @param {{ q: string | null, kommun: string | null, oppna: boolean }} request
 *   from `parseSearchRequest`
 * @returns {{ text: string, values: unknown[] }}
 */
export function buildProposalSearchQuery({ q, kommun, oppna }) {
  const words = q ? [...new Set(q.toLowerCase().split(/\s+/))].slice(0, MAX_WORDS) : []
  const values = words.map(likePattern)
  const conditions = values.map((_, i) => `${HAYSTACK} ILIKE $${i + 1}`)
  const titleHits = values.map((_, i) => `(p.title ILIKE $${i + 1})::int`)
  if (kommun) {
    values.push(kommun)
    conditions.push(`p.municipality_safe_name = $${values.length}`)
  }
  if (oppna) conditions.push('p.voting_active')

  const order =
    titleHits.length > 0
      ? `${titleHits.join(' + ')} DESC, p.voting_active DESC, length(p.title), p.id`
      : 'p.voting_active DESC, p.title, p.id'

  return {
    text:
      `SELECT ${COLUMNS} FROM proposals_public p` +
      ` JOIN municipalities m ON m.safe_name = p.municipality_safe_name AND m.in_system` +
      ` WHERE ${conditions.join(' AND ')}` +
      ` ORDER BY ${order}` +
      ` LIMIT ${MAX_RESULTS}`,
    values,
  }
}
