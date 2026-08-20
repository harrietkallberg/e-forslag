/** Canonical Göteborg id across map, Hemkommun, and Förslag (#41). */
export const GBG_MUNICIPALITY_SAFE_NAME = 'goteborg-1480'

const LEGACY_GBG_SAFE_NAMES = new Set(['goteborg'])

export function canonicalMunicipalitySafeName(safeName: string | null | undefined): string {
  const value = String(safeName ?? '')
  if (LEGACY_GBG_SAFE_NAMES.has(value)) return GBG_MUNICIPALITY_SAFE_NAME
  return value
}

export function municipalitySafeNamesMatch(
  left: string | null | undefined,
  right: string | null | undefined,
): boolean {
  const a = canonicalMunicipalitySafeName(left)
  const b = canonicalMunicipalitySafeName(right)
  return Boolean(a) && a === b
}
