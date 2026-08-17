/**
 * Per-Kommun decision mapping workspace for secret-gated ops.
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

  return {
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
    async getMapping(municipalitySafeName, rawDecision) {
      const row = mappingRows.get(mappingKey(municipalitySafeName, rawDecision))
      return row ? { ...row } : null
    },
    async upsertMapping(row) {
      mappingRows.set(mappingKey(row.municipality_safe_name, row.raw_decision), {
        ...row,
      })
    },
    async deleteMapping(municipalitySafeName, rawDecision) {
      mappingRows.delete(mappingKey(municipalitySafeName, rawDecision))
    },
    async reapplyToProposals(municipalitySafeName, rawDecision, fields) {
      for (let i = 0; i < proposalRows.length; i += 1) {
        const row = proposalRows[i]
        if (
          row.municipality_safe_name === municipalitySafeName &&
          row.raw_decision === rawDecision
        ) {
          proposalRows[i] = { ...row, ...fields }
        }
      }
    },
    async getProposal(municipalitySafeName, matterId) {
      const row = proposalRows.find(
        (p) =>
          p.municipality_safe_name === municipalitySafeName &&
          p.matter_id === matterId,
      )
      return row ? { ...row } : null
    },
  }
}

function toWorkspaceMapping(row) {
  return {
    raw_decision: row.raw_decision,
    standardized_decision: row.standardized_decision,
    progress_num: row.progress_num ?? null,
  }
}

export function mappingProgressNum(standardizedDecision, existingRow) {
  if (!existingRow) return null
  if (existingRow.standardized_decision === standardizedDecision) {
    return existingRow.progress_num ?? null
  }
  if (standardizedDecision === 'Avvisat utan publicering') return null
  return existingRow.progress_num ?? null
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
 *     getMapping(municipalitySafeName: string, rawDecision: string): Promise<object | null>,
 *     upsertMapping(row: object): Promise<void>,
 *     deleteMapping(municipalitySafeName: string, rawDecision: string): Promise<void>,
 *     reapplyToProposals(municipalitySafeName: string, rawDecision: string, fields: object): Promise<void>,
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

  const existing = await deps.store.getMapping(municipalitySafeName, rawDecision)
  const progressNum = mappingProgressNum(standardizedDecision, existing)
  const row = {
    municipality_safe_name: municipalitySafeName,
    raw_decision: rawDecision,
    standardized_decision: standardizedDecision,
    progress_num: progressNum,
  }
  await deps.store.upsertMapping(row)
  try {
    await deps.store.reapplyToProposals(municipalitySafeName, rawDecision, {
      standardized_decision: standardizedDecision,
      progress_num: progressNum,
    })
  } catch (err) {
    if (existing) await deps.store.upsertMapping(existing)
    else await deps.store.deleteMapping(municipalitySafeName, rawDecision)
    throw err
  }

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
