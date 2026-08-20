/** Canonical Göteborg id across map, Hemkommun, and Förslag (#41). */
export const GBG_MUNICIPALITY_SAFE_NAME = 'goteborg-1480'

const LEGACY_GBG_SAFE_NAMES = new Set(['goteborg'])

export function canonicalMunicipalitySafeName(safeName) {
  const value = String(safeName ?? '')
  if (LEGACY_GBG_SAFE_NAMES.has(value)) return GBG_MUNICIPALITY_SAFE_NAME
  return value
}
