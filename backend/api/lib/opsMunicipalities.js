/**
 * Secret-gated ops kommuner list. Feed URLs stay here — never on the public API.
 */

import { timingSafeEqual } from 'node:crypto'

export function createMemoryOpsMunicipalitiesStore(seed = []) {
  return {
    async listAll() {
      return seed.map((row) => ({ ...row }))
    },
  }
}

function secretsMatch(expected, provided) {
  if (!expected || !provided) return false
  const a = Buffer.from(expected)
  const b = Buffer.from(provided)
  if (a.length !== b.length) return false
  return timingSafeEqual(a, b)
}

/** Ops list shape: identity, Ansluten, and scrape feeds — not map geometry. */
export function toOpsMunicipality(row) {
  return {
    municipality_code: row.municipality_code,
    safe_name: row.safe_name,
    proper_name: row.proper_name,
    in_system: row.in_system,
    base_url: row.base_url ?? null,
    active_url: row.active_url ?? null,
    archived_url: row.archived_url ?? null,
  }
}

/**
 * @param {{
 *   adminSecret: string | null | undefined,
 *   municipalities: { listAll(): Promise<object[]> },
 * }} deps
 * @param {{ providedSecret: string | null | undefined }} input
 */
export async function listOpsMunicipalities(deps, { providedSecret }) {
  if (!deps.adminSecret) {
    return { status: 500, body: { error: 'Server missing ADMIN_SECRET' } }
  }
  if (!secretsMatch(deps.adminSecret, providedSecret)) {
    return { status: 401, body: { error: 'Unauthorized' } }
  }
  const rows = await deps.municipalities.listAll()
  return { status: 200, body: rows.map(toOpsMunicipality) }
}
