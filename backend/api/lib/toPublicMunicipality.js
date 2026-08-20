import { canonicalMunicipalitySafeName } from './municipalitySafeName.js'

/**
 * Standard-provider leave entry from list-feed URLs.
 * `{host}/forslag/activedata|archiveddata/{id}` → `{host}/oversikt/overview/{id}`
 * Returns null when the row is not on that pattern (odd providers later).
 */
export function deriveLamnalank(row) {
  const feed = row.active_url || row.archived_url || ''
  if (!feed.includes('/forslag/')) return null

  const host = feed.split('/forslag/')[0]
  const match = feed.match(/\/(?:activedata|archiveddata)\/(\d+)/)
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
