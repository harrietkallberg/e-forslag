import type { MunicipalityMapData } from '../hooks/useMunicipalityMap'

/**
 * Resolve a municipality code (safe_name) to a human-friendly display name
 * using our centralized municipality map data.
 */
export function getMunicipalityDisplayNameFromMap(
  code: string,
  inSystemData: MunicipalityMapData[],
): string {
  const normalized = code.toLowerCase()

  const municipality = inSystemData.find(
    (m) => m.safe_name?.toLowerCase() === normalized,
  )

  // Fall back to simple capitalization if we can't find a match
  return municipality?.proper_name || code.charAt(0).toUpperCase() + code.slice(1)
}


