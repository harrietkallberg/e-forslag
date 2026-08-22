import { canonicalMunicipalitySafeName } from './municipalitySafeName.js'

/**
 * Standard-provider leave entry from list-feed URLs.
 * `{host}/forslag/{validated-feed-path}/{id}` → `{host}/oversikt/overview/{id}`
 * Returns null when the row is not on that pattern (odd providers later).
 */
export function deriveLamnalank(row) {
  const feed = row.active_url || row.archived_url || ''
  if (!feed.includes('/forslag/') || !URL.canParse(feed)) return null
  const configuredPath = feed.slice(feed.indexOf('/forslag/') + '/forslag/'.length)
  try {
    if (configuredPath.split('/').some((segment) => decodeURIComponent(segment) === '..')) return null
  } catch {
    return null
  }
  const parsedFeed = new URL(feed)
  if (!['http:', 'https:'].includes(parsedFeed.protocol)) return null
  if (parsedFeed.search || parsedFeed.hash) return null
  if (!parsedFeed.pathname.startsWith('/forslag/')) return null

  const host = parsedFeed.origin
  const match = parsedFeed.pathname.match(/^\/forslag\/(?:[^/]+\/)+(\d+)$/)
  if (!host || !match) return null

  return `${host}/oversikt/overview/${match[1]}`
}

/**
 * Shape a municipalities row for the public HTTP API.
 * Exposes Lämnalänk; never leaks scrape feed URLs.
 */
export function toPublicMunicipality(row) {
  return {
    municipality_code: row.municipality_code,
    in_system: row.in_system,
    proper_name: row.proper_name,
    safe_name: canonicalMunicipalitySafeName(row.safe_name),
    path: row.coordinates ?? null,
    lamnalank: deriveLamnalank(row),
  }
}
