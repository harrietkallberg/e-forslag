/**
 * Efterfrågan: distinct anonymous client tokens that set a non-Ansluten
 * Kommun as Hemkommun. Not verified citizens — outreach signal only.
 */

export function createMemoryEfterfraganStore() {
  /** @type {Set<string>} */
  const keys = new Set()

  return {
    async upsert(clientToken, municipalitySafeName) {
      keys.add(`${clientToken}\0${municipalitySafeName}`)
    },
    async countDistinctTokens(municipalitySafeName) {
      let n = 0
      for (const key of keys) {
        if (key.endsWith(`\0${municipalitySafeName}`)) n += 1
      }
      return n
    },
  }
}

/**
 * @param {{
 *   municipalities: { findBySafeName(safeName: string): Promise<{ in_system: boolean } | null> },
 *   efterfragan: { upsert(clientToken: string, municipalitySafeName: string): Promise<void> },
 * }} deps
 * @param {{ clientToken: string, municipalitySafeName: string }} input
 */
export async function recordEfterfragan(deps, { clientToken, municipalitySafeName }) {
  const municipality = await deps.municipalities.findBySafeName(municipalitySafeName)
  if (!municipality || municipality.in_system) {
    return { recorded: false }
  }

  await deps.efterfragan.upsert(clientToken, municipalitySafeName)
  return { recorded: true }
}

/**
 * @param {{ countDistinctTokens(municipalitySafeName: string): Promise<number> }} store
 */
export async function countEfterfragan(store, municipalitySafeName) {
  return store.countDistinctTokens(municipalitySafeName)
}
