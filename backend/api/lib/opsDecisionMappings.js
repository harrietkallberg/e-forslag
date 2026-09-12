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
 *   kommuner?: Array<Record<string, unknown>>,
 *   mappings?: Array<Record<string, unknown>>,
 *   proposals?: Array<Record<string, unknown>>,
 * }} [seed]
 */
export function createMemoryOpsDecisionStore({
  kommuner = [],
  mappings = [],
  proposals = [],
} = {}) {
  const mappingRows = new Map()
  for (const row of mappings) {
    mappingRows.set(
      mappingKey(row.municipality_safe_name, row.raw_decision),
      { needs_new_value_note: null, ...row },
    )
  }
  const kommunRows = kommuner.map((row) => ({ ...row }))
  const proposalRows = proposals.map((row) => ({ ...row }))
  let listedMappings = false

  const store = {
    /** The Kommun's name and Tröskel, or null when there is no such Kommun. */
    async getKommun(municipalitySafeName) {
      const found = kommunRows.find((row) => row.safe_name === municipalitySafeName)
      return found ? { ...found } : null
    },
    /**
     * One row per Förslag that carries a raw label: what the workspace counts
     * and what a preview resolves. `delisted` stands for
     * `proposal_enrichment.delisted_at`, which beats any mapping (ADR 0002).
     */
    async listProposalLabels(municipalitySafeName) {
      return proposalRows
        .filter(
          (row) =>
            row.municipality_safe_name === municipalitySafeName && row.raw_decision != null,
        )
        .map((row) => ({
          raw_decision: row.raw_decision,
          title: row.title ?? null,
          votes: row.votes ?? null,
          voting_active: Boolean(row.voting_active),
          delisted: row.delisted_at != null,
        }))
    },
    /**
     * Every draft or none, like the real store's single statement: a row the
     * database would refuse fails the whole set before any of it is written.
     */
    async applyDrafts(municipalitySafeName, drafts) {
      for (const draft of drafts) {
        const refusal = mappingRefusal(draft.standardized_decision, draft.utfall)
        if (refusal) throw new Error(`decision_mappings refused ${draft.raw_decision}: ${refusal}`)
        const note = draft.needs_new_value_note
        if (note !== null && note.trim() === '') {
          throw new Error(`decision_mappings refused ${draft.raw_decision}: blank note`)
        }
      }
      for (const draft of drafts) {
        mappingRows.set(mappingKey(municipalitySafeName, draft.raw_decision), {
          municipality_safe_name: municipalitySafeName,
          raw_decision: draft.raw_decision,
          standardized_decision: draft.standardized_decision,
          utfall: draft.utfall,
          needs_new_value_note: draft.needs_new_value_note,
        })
      }
    },
    async listFlaggedMappings() {
      return [...mappingRows.values()]
        .filter((row) => row.needs_new_value_note != null)
        .map((row) => ({
          ...row,
          proper_name:
            kommunRows.find((kommun) => kommun.safe_name === row.municipality_safe_name)
              ?.proper_name ?? null,
        }))
    },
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
 *     getKommun(municipalitySafeName: string): Promise<object | null>,
 *     listMappings(municipalitySafeName: string): Promise<object[]>,
 *     listProposalLabels(municipalitySafeName: string): Promise<object[]>,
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

  const workspace = await readDecisionWorkspace(deps.store, municipalitySafeName)
  if (!workspace) return UNKNOWN_KOMMUN
  return { status: 200, body: workspace }
}

const UNKNOWN_KOMMUN = Object.freeze({ status: 404, body: { error: 'Unknown Kommun' } })

/** How many example titles the workspace shows per raw label. */
const EXAMPLE_TITLE_COUNT = 3

/** A label the workspace shows, and so one a draft may name. */
function isWorkspaceLabel(raw) {
  return !isBlankRaw(raw) && !isSentinelRaw(raw)
}

function median(values) {
  if (values.length === 0) return null
  const sorted = [...values].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)
  return sorted.length % 2 === 1 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

/**
 * Everything one Kommun's workspace shows, or null when there is no such
 * Kommun.
 * @param {{
 *   getKommun(municipalitySafeName: string): Promise<object | null>,
 *   listMappings(municipalitySafeName: string): Promise<object[]>,
 *   listProposalLabels(municipalitySafeName: string): Promise<object[]>,
 * }} store
 * @param {string} municipalitySafeName
 */
async function readDecisionWorkspace(store, municipalitySafeName) {
  const kommun = await store.getKommun(municipalitySafeName)
  if (!kommun) return null
  const [mappings, labelRows] = await Promise.all([
    store.listMappings(municipalitySafeName),
    store.listProposalLabels(municipalitySafeName),
  ])
  return buildDecisionWorkspace(kommun, mappings, labelRows)
}

/**
 * The workspace for one Kommun: its Tröskel, and every raw label — mapped or
 * not — with how many Förslag carry it, their votes against the Tröskel, a few
 * example titles, the label's Status and Utfall, and its "behöver nytt värde"
 * note.
 *
 * The Tröskel is sent with whether an operator confirmed it (ADR 0010), so
 * the page never shows an estimate as though the Kommun had stated it. With no
 * Tröskel at all, `reached_troskel` is null rather than zero: nobody can have
 * reached a number that does not exist.
 *
 * Unmapped labels come first, because each one hides its Förslag (ADR 0009);
 * then the labels most Förslag carry. The blank label and ADR 0002's sentinel
 * are left out — neither can be mapped from here.
 */
function buildDecisionWorkspace(kommun, mappings, labelRows) {
  const troskel = kommun.voting_threshold ?? null
  const byLabel = new Map()
  const entry = (raw) => {
    if (!byLabel.has(raw)) byLabel.set(raw, { forslag: [], mapping: null })
    return byLabel.get(raw)
  }
  for (const row of labelRows) {
    if (isWorkspaceLabel(row.raw_decision)) entry(row.raw_decision).forslag.push(row)
  }
  for (const mapping of mappings) {
    if (isWorkspaceLabel(mapping.raw_decision)) entry(mapping.raw_decision).mapping = mapping
  }

  const labels = [...byLabel].map(([rawDecision, { forslag, mapping }]) => {
    const votes = forslag.map((row) => row.votes).filter((v) => typeof v === 'number')
    return {
      raw_decision: rawDecision,
      forslag: forslag.length,
      reached_troskel: troskel === null ? null : votes.filter((v) => v >= troskel).length,
      median_votes: median(votes),
      example_titles: forslag
        .filter((row) => row.title)
        .sort((a, b) => (b.votes ?? -1) - (a.votes ?? -1))
        .slice(0, EXAMPLE_TITLE_COUNT)
        .map((row) => row.title),
      standardized_decision: mapping?.standardized_decision ?? null,
      utfall: mapping?.utfall ?? null,
      needs_new_value_note: mapping?.needs_new_value_note ?? null,
    }
  })
  labels.sort(
    (a, b) =>
      Number(a.standardized_decision !== null) - Number(b.standardized_decision !== null) ||
      b.forslag - a.forslag ||
      a.raw_decision.localeCompare(b.raw_decision, 'sv'),
  )

  return {
    kommun: {
      safe_name: kommun.safe_name,
      proper_name: kommun.proper_name,
      troskel,
      troskel_manually_verified: Boolean(kommun.voting_threshold_manually_verified),
    },
    labels,
  }
}

/**
 * @param {{
 *   adminSecret: string | null | undefined,
 *   store: {
 *     applyMapping(row: object): Promise<void>,
 *     getKommun(municipalitySafeName: string): Promise<object | null>,
 *     listMappings(municipalitySafeName: string): Promise<object[]>,
 *     listProposalLabels(municipalitySafeName: string): Promise<object[]>,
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

  // The same body the GET answers with: one shape for the workspace, whichever
  // request produced it.
  const workspace = await readDecisionWorkspace(deps.store, municipalitySafeName)
  if (!workspace) return UNKNOWN_KOMMUN
  return { status: 200, body: workspace }
}

const ROSTNING_PAGAR = 'Röstning pågår'

/**
 * The Statusar a visitor may see. The other two, Avvisat utan publicering and
 * Ej längre listad, keep a Förslag off every visitor surface (ADR 0005).
 */
const VISIBLE_STATUSES = Object.freeze([
  ROSTNING_PAGAR,
  'Utredning pågår',
  STATUS_ALLOWING_UTFALL,
  'Utreds ej, för få röster',
])

/**
 * A Förslag's Status and Utfall as `proposals_public` resolves them
 * (migration 0005; ADR 0009, 0011, 0015), in the same order:
 *
 *   1. delisted by reconcile: Ej längre listad, no Utfall, whatever the
 *      label is mapped to (ADR 0002);
 *   2. still open with no label: Röstning pågår (ADR 0011);
 *   3. otherwise whatever the label's mapping row says — nothing at all when
 *      nobody has mapped it.
 *
 * The preview is only honest if this agrees with the view, which is what the
 * end-to-end check on a branch compares.
 *
 * @param {{ raw_decision: string | null, voting_active: boolean, delisted: boolean }} forslag
 * @param {{ standardized_decision: string, utfall?: string | null } | undefined} mapping
 */
export function resolveForslag(forslag, mapping) {
  if (forslag.delisted) return { status: 'Ej längre listad', utfall: null }
  if (forslag.raw_decision == null && forslag.voting_active) {
    return { status: ROSTNING_PAGAR, utfall: null }
  }
  return {
    status: mapping?.standardized_decision ?? null,
    utfall: mapping?.utfall ?? null,
  }
}

/**
 * The view's WHERE: a Förslag the Kommun has said nothing about, or one whose
 * Status is visible. An unmapped label resolves to no Status, and a Förslag
 * that carries one is hidden (ADR 0009's fail-closed).
 */
function isVisible(forslag, resolved) {
  if (resolved.status === null) return forslag.raw_decision == null
  return VISIBLE_STATUSES.includes(resolved.status)
}

/** Longest "behöver nytt värde" note accepted: a paragraph, not an essay. */
export const NEEDS_NEW_VALUE_NOTE_MAX_LENGTH = 1000

/**
 * Checks a set of drafts against one Kommun's labels and the national sets,
 * all of them before anything is used, so a refused set changes nothing.
 *
 * A draft states the label's whole meaning: its Status, its Utfall and its
 * "behöver nytt värde" note. `utfall` and `needs_new_value_note` must be
 * present, null meaning none — unlike the single-row PUT, there is no
 * "omitted keeps it" here, so a set of drafts means exactly what it says.
 *
 * @param {unknown} drafts
 * @param {Set<string>} knownLabels the raw labels the workspace shows
 * @returns {{ error: string } | { drafts: Array<{ raw_decision: string, standardized_decision: string, utfall: string | null, needs_new_value_note: string | null }> }}
 */
function checkDrafts(drafts, knownLabels) {
  if (!Array.isArray(drafts) || drafts.length === 0) {
    return { error: 'drafts must be a non-empty list' }
  }
  const seen = new Set()
  const checked = []
  for (const draft of drafts) {
    if (draft === null || typeof draft !== 'object') {
      return { error: 'Each draft must be an object' }
    }
    const raw = draft.raw_decision
    if (typeof raw !== 'string' || !isWorkspaceLabel(raw)) {
      return { error: 'Invalid raw_decision' }
    }
    const at = (message) => ({ error: `${raw}: ${message}` })
    if (!knownLabels.has(raw)) return at('not a raw label of this Kommun')
    if (seen.has(raw)) return at('drafted twice')
    seen.add(raw)
    if (typeof draft.standardized_decision !== 'string') return at('Invalid Status')
    if (!('utfall' in draft)) return at('utfall is required (null for none)')
    if (draft.utfall !== null && typeof draft.utfall !== 'string') return at('Invalid Utfall')
    const refusal = mappingRefusal(draft.standardized_decision, draft.utfall)
    if (refusal) return at(refusal)
    if (!('needs_new_value_note' in draft)) {
      return at('needs_new_value_note is required (null for not flagged)')
    }
    const note = draft.needs_new_value_note
    if (note !== null && typeof note !== 'string') return at('Invalid needs_new_value_note')
    const trimmed = note === null ? null : note.trim()
    if (trimmed === '') return at('A "behöver nytt värde" note must say what is missing')
    if (trimmed !== null && trimmed.length > NEEDS_NEW_VALUE_NOTE_MAX_LENGTH) {
      return at(`needs_new_value_note is longer than ${NEEDS_NEW_VALUE_NOTE_MAX_LENGTH} characters`)
    }
    checked.push({
      raw_decision: raw,
      standardized_decision: draft.standardized_decision,
      utfall: draft.utfall,
      needs_new_value_note: trimmed,
    })
  }
  return { drafts: checked }
}

/** The raw labels one Kommun's workspace shows, so the ones a draft may name. */
function workspaceLabels(mappings, labelRows) {
  const labels = new Set()
  for (const row of [...labelRows, ...mappings]) {
    if (isWorkspaceLabel(row.raw_decision)) labels.add(row.raw_decision)
  }
  return labels
}

/**
 * What a set of drafts would do to one Kommun's Förslag, resolved the way the
 * view resolves them, before and after:
 *
 *   - `changing_label`: Förslag whose Status or Utfall changes — what a
 *     visitor's chip reads, or whether it has one;
 *   - `becoming_hidden` / `becoming_visible`: those that leave or reach
 *     visitor surfaces;
 *   - `aktiva_affected`: those among them that are Aktiva (Status Röstning
 *     pågår) now or would be after. A draft can never target Röstning pågår,
 *     so in practice these are Aktiva that stop being Aktiva — the legacy
 *     rows that map an open Kommun's label to Röstning pågår (ADR 0011).
 *
 * A draft that only flags a label changes nothing here.
 */
function previewCounts(mappings, labelRows, drafts) {
  const current = new Map(mappings.map((row) => [row.raw_decision, row]))
  const drafted = new Map(drafts.map((row) => [row.raw_decision, row]))
  const counts = {
    changing_label: 0,
    becoming_hidden: 0,
    becoming_visible: 0,
    aktiva_affected: 0,
  }
  for (const forslag of labelRows) {
    const draft = drafted.get(forslag.raw_decision)
    if (!draft) continue
    const before = resolveForslag(forslag, current.get(forslag.raw_decision))
    const after = resolveForslag(forslag, draft)
    if (before.status === after.status && before.utfall === after.utfall) continue
    counts.changing_label += 1
    const wasVisible = isVisible(forslag, before)
    const isNowVisible = isVisible(forslag, after)
    if (wasVisible && !isNowVisible) counts.becoming_hidden += 1
    if (!wasVisible && isNowVisible) counts.becoming_visible += 1
    if (before.status === ROSTNING_PAGAR || after.status === ROSTNING_PAGAR) {
      counts.aktiva_affected += 1
    }
  }
  return counts
}

/**
 * Granska: what the drafts would do, computed from the current mappings
 * without writing anything.
 *
 * @param {{
 *   adminSecret: string | null | undefined,
 *   store: {
 *     getKommun(municipalitySafeName: string): Promise<object | null>,
 *     listMappings(municipalitySafeName: string): Promise<object[]>,
 *     listProposalLabels(municipalitySafeName: string): Promise<object[]>,
 *   },
 *   limiter?: { isLimited(clientKey: string): boolean, recordFailure(clientKey: string): void },
 * }} deps
 * @param {{
 *   providedSecret: string | null | undefined,
 *   clientKey?: string,
 *   municipalitySafeName: string,
 *   drafts: unknown,
 * }} input
 */
export async function previewOpsDecisionDrafts(
  deps,
  { providedSecret, clientKey, municipalitySafeName, drafts },
) {
  const denied = authorizeOps(deps, { providedSecret, clientKey })
  if (denied) return denied

  const read = await readCheckedDrafts(deps.store, municipalitySafeName, drafts)
  if (read.refused) return read.refused
  const { mappings, labelRows, checked } = read
  return { status: 200, body: previewCounts(mappings, labelRows, checked) }
}

/**
 * Spara: every draft applied in one write, or none of them (spec, Phase B).
 *
 * The whole set is checked first, against this Kommun's labels and the
 * national sets, so a refused set never reaches the store; the store then
 * applies it as one statement, so a row the database refuses takes the rest
 * with it. Answers with the workspace as it now is.
 *
 * @param {{
 *   adminSecret: string | null | undefined,
 *   store: {
 *     getKommun(municipalitySafeName: string): Promise<object | null>,
 *     listMappings(municipalitySafeName: string): Promise<object[]>,
 *     listProposalLabels(municipalitySafeName: string): Promise<object[]>,
 *     applyDrafts(municipalitySafeName: string, drafts: object[]): Promise<void>,
 *   },
 *   limiter?: { isLimited(clientKey: string): boolean, recordFailure(clientKey: string): void },
 * }} deps
 * @param {{
 *   providedSecret: string | null | undefined,
 *   clientKey?: string,
 *   municipalitySafeName: string,
 *   drafts: unknown,
 * }} input
 */
export async function saveOpsDecisionDrafts(
  deps,
  { providedSecret, clientKey, municipalitySafeName, drafts },
) {
  const denied = authorizeOps(deps, { providedSecret, clientKey })
  if (denied) return denied

  const read = await readCheckedDrafts(deps.store, municipalitySafeName, drafts)
  if (read.refused) return read.refused
  await deps.store.applyDrafts(municipalitySafeName, read.checked)

  const workspace = await readDecisionWorkspace(deps.store, municipalitySafeName)
  if (!workspace) return UNKNOWN_KOMMUN
  return { status: 200, body: workspace }
}

/**
 * The Kommun's mappings and labelled Förslag, with the drafts checked against
 * them — or the refusal to answer with instead.
 */
async function readCheckedDrafts(store, municipalitySafeName, drafts) {
  const kommun = await store.getKommun(municipalitySafeName)
  if (!kommun) return { refused: UNKNOWN_KOMMUN }
  const [mappings, labelRows] = await Promise.all([
    store.listMappings(municipalitySafeName),
    store.listProposalLabels(municipalitySafeName),
  ])
  const checked = checkDrafts(drafts, workspaceLabels(mappings, labelRows))
  if ('error' in checked) {
    return { refused: { status: 400, body: { error: checked.error } } }
  }
  return { refused: null, mappings, labelRows, checked: checked.drafts }
}

/**
 * Every mapping flagged "behöver nytt värde", across all Kommuner, so each gap
 * can become an issue. Ops can flag; only a product decision adds a value
 * (ADR 0015).
 *
 * @param {{
 *   adminSecret: string | null | undefined,
 *   store: { listFlaggedMappings(): Promise<object[]> },
 *   limiter?: { isLimited(clientKey: string): boolean, recordFailure(clientKey: string): void },
 * }} deps
 * @param {{ providedSecret: string | null | undefined, clientKey?: string }} input
 */
export async function listFlaggedDecisionMappings(deps, { providedSecret, clientKey }) {
  const denied = authorizeOps(deps, { providedSecret, clientKey })
  if (denied) return denied

  const rows = await deps.store.listFlaggedMappings()
  const flagged = rows
    .map((row) => ({
      municipality_safe_name: row.municipality_safe_name,
      proper_name: row.proper_name,
      raw_decision: row.raw_decision,
      standardized_decision: row.standardized_decision,
      utfall: row.utfall ?? null,
      needs_new_value_note: row.needs_new_value_note,
    }))
    .sort(
      (a, b) =>
        a.municipality_safe_name.localeCompare(b.municipality_safe_name) ||
        a.raw_decision.localeCompare(b.raw_decision, 'sv'),
    )
  return { status: 200, body: { flagged } }
}
