/**
 * Per-Kommun decision mapping workspace for secret-gated ops.
 *
 * A mapping is written in exactly one row; every Förslag reflects it on the
 * next read, because `proposals_public` computes Status by joining this table
 * (ADR 0009). Nothing is stamped onto Förslag here, and no `progress_num` is
 * carried through — it is dropped, not normalised.
 *
 * The row holds a raw label's whole meaning: a Status and, when the label
 * states what was decided, an Utfall (ADR 0015). Both are written together,
 * so moving a label off Beslut fattat takes its Utfall with it.
 */

import { authorizeOps } from './opsMunicipalities.js'
import { ORPHAN_RAW_DECISION } from './orphanStatus.js'

/**
 * The Statusar an operator may map a raw label to: ADR 0015's six, less
 * Röstning pågår, which comes from `voting_active` (ADR 0011). This list, the
 * database CHECKs, `etl/transform/decision_mapping.py`,
 * `frontend/src/lib/adminApi.ts` and `frontend/src/lib/standardizedDecisions.ts`
 * change together.
 */
export const AVSLUTADE_MAPPING_TARGETS = Object.freeze([
  'Avvisat utan publicering',
  'Utreds ej, för få röster',
  'Ej längre listad',
  'Utredning pågår',
  'Beslut fattat',
])

/** ADR 0015's Utfall. Each is allowed only beside `STATUS_ALLOWING_UTFALL`. */
export const UTFALL_TARGETS = Object.freeze([
  'Genomförs',
  'Genomförs delvis',
  'Tas med i framtida planering',
  'Genomförs ej',
])

export const STATUS_ALLOWING_UTFALL = 'Beslut fattat'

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
     *
     * Decides the Utfall the way the real store's single upsert does: as
     * given when `utfall` is in `row`, kept when it is left out, and cleared
     * for any Status but Beslut fattat.
     */
    async applyMapping(row) {
      const key = mappingKey(row.municipality_safe_name, row.raw_decision)
      let utfall = null
      if (row.standardized_decision === STATUS_ALLOWING_UTFALL) {
        utfall = 'utfall' in row ? row.utfall : (mappingRows.get(key)?.utfall ?? null)
      }
      mappingRows.set(key, { ...row, utfall })
    },
  }
  return store
}

function toWorkspaceMapping(row) {
  return {
    raw_decision: row.raw_decision,
    standardized_decision: row.standardized_decision,
    utfall: row.utfall ?? null,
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
 * Why a Status/Utfall pair cannot be written, or null when it can.
 *
 * The database refuses the same pairs (migration 0005); refusing here too is
 * what turns an operator's mistake into a 400 naming it, rather than a 500
 * naming a constraint.
 *
 * @param {string} standardizedDecision
 * @param {string | null} utfall
 */
export function mappingRefusal(standardizedDecision, utfall) {
  if (!AVSLUTADE_MAPPING_TARGETS.includes(standardizedDecision)) {
    return 'Invalid Status'
  }
  if (utfall === null) return null
  if (!UTFALL_TARGETS.includes(utfall)) return 'Invalid Utfall'
  if (standardizedDecision !== STATUS_ALLOWING_UTFALL) {
    return `An Utfall is only allowed with Status ${STATUS_ALLOWING_UTFALL}`
  }
  return null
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
 *   utfall?: string | null,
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
    utfall,
  },
) {
  const denied = authorizeOps(deps, { providedSecret, clientKey })
  if (denied) return denied

  if (isBlankRaw(rawDecision) || isSentinelRaw(rawDecision)) {
    return { status: 400, body: { error: 'Invalid raw_decision' } }
  }

  // `utfall` left out means "not changing it", not "none". The ops page that
  // predates Utfall sends only a Status, and re-saving one of migration 0005's
  // rewritten rows must not quietly erase what the Kommun decided. The store
  // keeps it while the Status stays Beslut fattat, in the same statement that
  // writes the Status (see `applyMapping`), so nothing is read first. Only a
  // sent Utfall needs checking here; a kept one already passed the CHECKs.
  const refusal = mappingRefusal(standardizedDecision, utfall ?? null)
  if (refusal) {
    return { status: 400, body: { error: refusal } }
  }

  await deps.store.applyMapping({
    municipality_safe_name: municipalitySafeName,
    raw_decision: rawDecision,
    standardized_decision: standardizedDecision,
    ...(utfall === undefined ? {} : { utfall }),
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
