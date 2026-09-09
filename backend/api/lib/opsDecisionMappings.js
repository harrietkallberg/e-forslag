/**
 * Per-Kommun decision mapping workspace for secret-gated ops.
 *
 * A mapping is written in exactly one row; every Förslag reflects it on the
 * next read, because `proposals_public` computes Status by joining this table
 * (ADR 0009). Nothing is stamped onto Förslag here, and no `progress_num` is
 * carried through — it is dropped, not normalised.
 */

import { authorizeOps } from './opsMunicipalities.js'
import { ORPHAN_RAW_DECISION } from './orphanStatus.js'

export const AVSLUTADE_MAPPING_TARGETS = Object.freeze([
  'Avvisat utan publicering',
  'Utreds ej, för få röster',
  'Ej längre listad',
  'Genomförs ej',
  'Utredning pågår',
  'Beslut fattat',
  'Genomförs',
])

function mappingKey(municipalitySafeName, rawDecision) {
  return `${municipalitySafeName}\0${rawDecision}`
}

function isBlankRaw(raw) {
  return raw == null || String(raw).trim() === ''
}

function isSentinelRaw(raw) {
  return String(raw).trim() === ORPHAN_RAW_DECISION
}

/**
 * Test double for the ops store. Its surface is exactly the real store's:
 * mappings can be listed and written, Förslag can only be read for their raw
 * labels. There is deliberately no way to write a Förslag from here — that is
 * the whole of ADR 0009 expressed as an interface.
 *
 * @param {{
 *   mappings?: Array<Record<string, unknown>>,
 *   proposals?: Array<Record<string, unknown>>,
 * }} [seed]
 */
export function createMemoryOpsDecisionStore({ mappings = [], proposals = [] } = {}) {
  const mappingRows = new Map()
  for (const row of mappings) {
    mappingRows.set(
      mappingKey(row.municipality_safe_name, row.raw_decision),
      { ...row },
    )
  }
  const proposalRows = proposals.map((row) => ({ ...row }))
  let listedMappings = false

  const store = {
    listedMappings() {
      return listedMappings
    },
    async listMappings(municipalitySafeName) {
      listedMappings = true
      const out = []
      for (const row of mappingRows.values()) {
        if (row.municipality_safe_name === municipalitySafeName) out.push({ ...row })
      }
      return out
    },
    async listProposalRawDecisions(municipalitySafeName) {
      return proposalRows
        .filter((row) => row.municipality_safe_name === municipalitySafeName)
        .map((row) => row.raw_decision)
    },
    /**
     * Writes the mapping and nothing else. Status is computed by join now
     * (ADR 0009), so there is no Förslag to reapply it to.
     */
    async applyMapping(row) {
      mappingRows.set(mappingKey(row.municipality_safe_name, row.raw_decision), { ...row })
    },
  }
  return store
}

function toWorkspaceMapping(row) {
  return {
    raw_decision: row.raw_decision,
    standardized_decision: row.standardized_decision,
  }
}

export function unmappedRawDecisions(mappings, rawDecisions) {
  const mapped = new Set(mappings.map((row) => row.raw_decision))
  const seen = new Set()
  const unmapped = []
  for (const raw of rawDecisions) {
    if (isBlankRaw(raw) || isSentinelRaw(raw)) continue
    if (mapped.has(raw)) continue
    if (seen.has(raw)) continue
    seen.add(raw)
    unmapped.push(raw)
  }
  return unmapped
}

/**
 * @param {{
 *   adminSecret: string | null | undefined,
 *   store: {
 *     listMappings(municipalitySafeName: string): Promise<object[]>,
 *     listProposalRawDecisions(municipalitySafeName: string): Promise<unknown[]>,
 *   },
 *   limiter?: { isLimited(clientKey: string): boolean, recordFailure(clientKey: string): void },
 * }} deps
 * @param {{
 *   providedSecret: string | null | undefined,
 *   clientKey?: string,
 *   municipalitySafeName: string,
 * }} input
 */
export async function getOpsDecisionWorkspace(
  deps,
  { providedSecret, clientKey, municipalitySafeName },
) {
  const denied = authorizeOps(deps, { providedSecret, clientKey })
  if (denied) return denied

  const mappings = await deps.store.listMappings(municipalitySafeName)
  const rawDecisions = await deps.store.listProposalRawDecisions(
    municipalitySafeName,
  )
  return {
    status: 200,
    body: {
      mappings: mappings.map(toWorkspaceMapping),
      unmapped: unmappedRawDecisions(mappings, rawDecisions),
    },
  }
}

/**
 * @param {{
 *   adminSecret: string | null | undefined,
 *   store: {
 *     applyMapping(row: object): Promise<void>,
 *     listMappings(municipalitySafeName: string): Promise<object[]>,
 *     listProposalRawDecisions(municipalitySafeName: string): Promise<unknown[]>,
 *   },
 *   limiter?: { isLimited(clientKey: string): boolean, recordFailure(clientKey: string): void },
 * }} deps
 * @param {{
 *   providedSecret: string | null | undefined,
 *   clientKey?: string,
 *   municipalitySafeName: string,
 *   rawDecision: string,
 *   standardizedDecision: string,
 * }} input
 */
export async function upsertOpsDecisionMapping(
  deps,
  {
    providedSecret,
    clientKey,
    municipalitySafeName,
    rawDecision,
    standardizedDecision,
  },
) {
  const denied = authorizeOps(deps, { providedSecret, clientKey })
  if (denied) return denied

  if (isBlankRaw(rawDecision) || isSentinelRaw(rawDecision)) {
    return { status: 400, body: { error: 'Invalid raw_decision' } }
  }
  if (!AVSLUTADE_MAPPING_TARGETS.includes(standardizedDecision)) {
    return { status: 400, body: { error: 'Invalid Status' } }
  }

  await deps.store.applyMapping({
    municipality_safe_name: municipalitySafeName,
    raw_decision: rawDecision,
    standardized_decision: standardizedDecision,
  })

  const mappings = await deps.store.listMappings(municipalitySafeName)
  const rawDecisions = await deps.store.listProposalRawDecisions(
    municipalitySafeName,
  )
  return {
    status: 200,
    body: {
      mappings: mappings.map(toWorkspaceMapping),
      unmapped: unmappedRawDecisions(mappings, rawDecisions),
    },
  }
}
