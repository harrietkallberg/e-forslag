/**
 * Admin-sync write path: upsert then reconcile leftovers so they leave Aktivt.
 * Active set and orphan-stamp permission come from the caller — never inferred
 * solely from payload voting_active (ADR 0002).
 *
 * `listByMunicipality` reads `proposals_public`, so the Status the reconcile
 * weighs is the one a visitor sees, computed by the view (ADR 0009/0011).
 */

import { orphanPatchForRow } from './orphanStatus.js'
import { PROPOSAL_WRITE_COLUMNS, splitProposalPatch } from './proposalWrite.js'

/**
 * In-memory proposals adapter for tests. It enforces the same ownership the
 * SQL store does: an upsert writes source- and ingest-owned columns only, and
 * a patch has to name a field some table owns (ADR 0008).
 * @param {Array<Record<string, unknown>>} [seed]
 */
export function createMemoryProposalsStore(seed = []) {
  /** @type {Map<string, Record<string, unknown>>} */
  const rows = new Map()
  for (const row of seed) {
    rows.set(key(row.municipality_safe_name, row.matter_id), { ...row })
  }

  return {
    async upsert(municipalitySafeName, incoming) {
      for (const row of incoming) {
        const matterId = String(row.matter_id)
        const k = key(municipalitySafeName, matterId)
        const writable = Object.fromEntries(
          PROPOSAL_WRITE_COLUMNS.filter((column) => column in row).map((column) => [
            column,
            row[column],
          ]),
        )
        rows.set(k, {
          ...rows.get(k),
          ...writable,
          municipality_safe_name: municipalitySafeName,
          matter_id: matterId,
        })
      }
      return incoming.length
    },
    async listByMunicipality(municipalitySafeName) {
      const out = []
      for (const row of rows.values()) {
        if (row.municipality_safe_name === municipalitySafeName) out.push({ ...row })
      }
      return out
    },
    async patchMatter(municipalitySafeName, matterId, fields) {
      const k = key(municipalitySafeName, matterId)
      const existing = rows.get(k)
      if (!existing) return
      const { proposals, enrichment } = splitProposalPatch(fields)
      rows.set(k, { ...existing, ...proposals, ...enrichment })
    },
    async get(municipalitySafeName, matterId) {
      const row = rows.get(key(municipalitySafeName, matterId))
      return row ? { ...row } : null
    },
  }
}

function key(municipalitySafeName, matterId) {
  return `${municipalitySafeName}\0${matterId}`
}

function attachRostlank({ matter_id: matterId, base_url: baseUrl }) {
  const id = String(matterId || '').trim()
  const base = String(baseUrl || '').trim()
  if (!id || !base) return null
  return `${base.replace(/\/$/, '')}/show/${id}`
}

/**
 * @param {Set<string>} active
 * @param {Iterable<string>} explicitArchived
 * @param {Set<string>} payloadIds
 */
function computeArchivedSet(active, explicitArchived, payloadIds) {
  return new Set(
    [...explicitArchived, ...payloadIds].filter((id) => !active.has(id)),
  )
}

/**
 * @param {{
 *   proposals: {
 *     upsert(municipalitySafeName: string, rows: object[]): Promise<number>,
 *     listByMunicipality(municipalitySafeName: string): Promise<object[]>,
 *     patchMatter(municipalitySafeName: string, matterId: string, fields: object): Promise<void>,
 *   },
 *   now?: () => Date,
 * }} deps
 * @param {{
 *   municipalitySafeName: string,
 *   rows: object[],
 *   activeMatterIds: Iterable<string>,
 *   archivedMatterIds?: Iterable<string>,
 *   orphanStampAllowed: boolean,
 *   orphanFallback: Record<string, unknown>,
 *   baseUrl?: string | null,
 * }} input
 */
export async function adminSync(
  deps,
  {
    municipalitySafeName,
    rows,
    activeMatterIds,
    archivedMatterIds = [],
    orphanStampAllowed,
    orphanFallback,
    baseUrl = null,
  },
) {
  const rowsByColumns = new Map()
  for (const row of rows) {
    const columns = JSON.stringify(Object.keys(row).sort())
    const compatibleRows = rowsByColumns.get(columns) ?? []
    compatibleRows.push(row)
    rowsByColumns.set(columns, compatibleRows)
  }
  let upserted = 0
  for (const compatibleRows of rowsByColumns.values()) {
    upserted += await deps.proposals.upsert(municipalitySafeName, compatibleRows)
  }
  const existing = await deps.proposals.listByMunicipality(municipalitySafeName)
  const active = new Set([...activeMatterIds].map(String))
  const explicitArchived = new Set([...archivedMatterIds].map(String))
  const payloadIds = new Set(rows.map((r) => String(r.matter_id)))
  const archived = computeArchivedSet(active, explicitArchived, payloadIds)

  for (const row of existing) {
    const matterId = String(row.matter_id)
    /** @type {Record<string, unknown>} */
    const patch = {}

    if (!active.has(matterId)) {
      if (row.voting_active) patch.voting_active = false
    }

    if (orphanStampAllowed && !active.has(matterId) && !archived.has(matterId)) {
      Object.assign(
        patch,
        orphanPatchForRow(row, orphanFallback, deps.now ? { now: deps.now } : undefined),
      )
    }

    if (!row.rostlank) {
      const link = attachRostlank({
        matter_id: matterId,
        base_url: baseUrl,
      })
      if (link) patch.rostlank = link
    }

    if (Object.keys(patch).length > 0) {
      await deps.proposals.patchMatter(municipalitySafeName, matterId, patch)
    }
  }

  return { ok: true, upserted }
}
