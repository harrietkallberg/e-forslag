import { canonicalMunicipalitySafeName, GBG_MUNICIPALITY_SAFE_NAME } from './municipalitySafeName'

const ADMIN_SECRET_KEY = 'fancy-cat-ops-secret'
const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string) || 'http://localhost:3000'

/**
 * One ops row. The `staged_*`/`staging_*` fields are the **staged kommun**
 * clock: `staged_at` is null whenever no staging is open, and the other three
 * follow it. A Kommun that is merely not Ansluten is not the same thing as one
 * an operator started connecting last night — the age is that difference, and
 * CONTEXT.md requires it to be on screen.
 *
 * `voting_threshold` keeps the storage label because that is the field name on
 * the wire. Nothing rendered borrows the word.
 */
export type OpsMunicipality = {
  municipality_code: number
  safe_name: string
  proper_name: string
  in_system: boolean
  base_url: string | null
  active_url: string | null
  archived_url: string | null
  staged_at: string | null
  staged_synced_at: string | null
  staging_age_hours: number | null
  staging_expires_at: string | null
  staged_prior_in_system: boolean | null
  voting_threshold: number | null
  voting_threshold_manually_verified: boolean
  /**
   * How many of the Kommun's raw labels nobody has mapped — each one hides its
   * Förslag (ADR 0009). Added by the list route only; connect and confirm do
   * not send it. Zero for a Kommun that is not Ansluten.
   */
  unmapped_label_count?: number
}

/**
 * What staging estimated the Kommun's **Tröskel** to be (ADR 0010). Staging
 * never saves it, and it is never shown as though the Kommun had stated it.
 *
 * `confidence` is the share of the Kommun's Förslag the estimate agrees with,
 * and it is the operator's signal rather than decoration. `likely_changed`
 * says that share is weak — which usually means the Kommun moved its Tröskel
 * during the period covered, not that the estimate is wrong.
 */
export type TroskelEstimate = {
  troskel: number
  confidence: number
  agreed: number
  considered: number
  likely_changed: boolean
}

/** Why there is no estimate. `sync_failed` is the one that forbids confirming. */
export const TROSKEL_ESTIMATE_REASONS = ['no_history', 'no_candidate', 'sync_failed'] as const
export type TroskelEstimateReason = (typeof TROSKEL_ESTIMATE_REASONS)[number]

/**
 * A staging's answer: the row as the list would show it, plus what this
 * request learned. Exactly one of `troskel_estimate` and
 * `troskel_estimate_reason` is non-null, so neither has to be read as
 * maybe-absent.
 */
export type ConnectKommunResult = OpsMunicipality & {
  sync_error?: string
  troskel_estimate: TroskelEstimate | null
  troskel_estimate_reason: TroskelEstimateReason | null
}

/**
 * Every way `POST /:safeName/confirm` can refuse, named.
 *
 * Four of them are 409s and two are 400s, so the status alone does not say
 * which happened — and the four are not one state. A Kommun that was never
 * staged, one whose staging expired and was **reverted** (Ansluten again, its
 * Förslag intact), one whose staging expired and was **discarded** (gone), and
 * one whose sync never succeeded are four different things for an operator to
 * do next.
 *
 * The alternative is matching on the server's English sentences on a surface
 * that speaks Swedish. `contracts/ops-payload.generated.json` pins this list
 * from the backend's own builder, and `opsPayloadContract.test.ts` fails if a
 * reason appears there that is missing here (ADR 0012).
 */
export const CONFIRM_REFUSAL_REASONS = [
  'not_staged',
  'expired_discarded',
  'expired_reverted',
  'no_mirror',
  'troskel_missing',
  'troskel_invalid',
] as const
export type ConfirmRefusalReason = (typeof CONFIRM_REFUSAL_REASONS)[number]

/**
 * A refused ops request, carrying the status and — where the route names one
 * — the refusal's own name, so the page branches on a fact rather than on the
 * server's prose. `message` stays the server's English: it is the last resort
 * for a refusal nobody anticipated, not something an operator is meant to
 * read.
 */
export class AdminApiError extends Error {
  readonly status: number
  readonly reason: string | null

  constructor(message: string, status: number, reason: string | null = null) {
    super(message)
    this.name = 'AdminApiError'
    this.status = status
    this.reason = reason
  }
}

/**
 * The named refusal behind a failed confirm, or null when the failure is
 * anything else — a network error, or a refusal the backend has since renamed.
 * Callers get a state they have a branch for, or nothing.
 */
export function confirmRefusalReason(err: unknown): ConfirmRefusalReason | null {
  if (!(err instanceof AdminApiError) || err.reason === null) return null
  return CONFIRM_REFUSAL_REASONS.find((reason) => reason === err.reason) ?? null
}

async function readError(res: Response): Promise<AdminApiError> {
  const body = (await res.json().catch(() => ({ error: res.statusText }))) as {
    error?: string
    reason?: string
  }
  return new AdminApiError(body.error || res.statusText, res.status, body.reason ?? null)
}

export function isConnectFormKommun(kommun: OpsMunicipality): boolean {
  return canonicalMunicipalitySafeName(kommun.safe_name) !== GBG_MUNICIPALITY_SAFE_NAME
}

export function extractServiceId(kommun: OpsMunicipality): string {
  const feed = kommun.active_url || kommun.archived_url || ''
  try {
    return new URL(feed).pathname.split('/').filter(Boolean).at(-1) ?? ''
  } catch {
    return ''
  }
}

export function extractFeedPath(
  feedUrl: string | null,
  baseUrl: string | null,
  fallback: string,
): string {
  if (!feedUrl || !baseUrl) return fallback
  try {
    const feed = new URL(feedUrl)
    const base = new URL(baseUrl)
    const basePath = base.pathname.endsWith('/') ? base.pathname : `${base.pathname}/`
    if (feed.origin !== base.origin || !feed.pathname.startsWith(basePath)) return fallback
    const relativeSegments = feed.pathname.slice(basePath.length).split('/').filter(Boolean)
    relativeSegments.pop()
    return relativeSegments.join('/') || fallback
  } catch {
    return fallback
  }
}

/**
 * One raw label in a Kommun's decision workspace, mapped or not.
 *
 * `standardized_decision` is null while nobody has mapped the label, which
 * hides every Förslag carrying it (ADR 0009). It can also be a Status an
 * operator can no longer choose — a legacy row on Röstning pågår — so it is a
 * string, not one of `AVSLUTADE_MAPPING_TARGETS`.
 *
 * `reached_troskel` is null when the Kommun has no Tröskel; `median_votes`
 * when none of its Förslag has a vote count. `needs_new_value_note` is the
 * "behöver nytt värde" flag: present means flagged.
 */
export type OpsDecisionLabel = {
  raw_decision: string
  forslag: number
  reached_troskel: number | null
  median_votes: number | null
  example_titles: string[]
  standardized_decision: string | null
  utfall: string | null
  needs_new_value_note: string | null
}

/**
 * One Kommun's decision workspace. The Tröskel comes with whether an operator
 * confirmed it, so an estimate is never shown as the Kommun's own number
 * (ADR 0010). GET, Spara and the single-row PUT all answer with this.
 */
export type OpsDecisionWorkspace = {
  kommun: {
    safe_name: string
    proper_name: string
    troskel: number | null
    troskel_manually_verified: boolean
  }
  labels: OpsDecisionLabel[]
}

/**
 * A draft states a label's whole meaning. `utfall` and
 * `needs_new_value_note` are always sent, null meaning none, so a save never
 * leans on the backend's "left out keeps it" path.
 */
export type OpsDecisionDraft = {
  raw_decision: string
  standardized_decision: MappingTarget
  utfall: UtfallValue | null
  needs_new_value_note: string | null
}

/** What Granska reports: counts of Förslag, before anything is saved. */
export type OpsDecisionPreview = {
  changing_label: number
  becoming_hidden: number
  becoming_visible: number
  aktiva_affected: number
}

/** A label an operator flagged "behöver nytt värde", with its Kommun. */
export type OpsFlaggedMapping = {
  municipality_safe_name: string
  proper_name: string
  raw_decision: string
  standardized_decision: string
  utfall: string | null
  needs_new_value_note: string
}

export type OpsFlaggedMappings = {
  flagged: OpsFlaggedMapping[]
}

/**
 * Avslutade Status values operators may map to (ADR 0005 as amended by ADR
 * 0015). Röstning pågår is excluded.
 */
export const AVSLUTADE_MAPPING_TARGETS = [
  'Avvisat utan publicering',
  'Utreds ej, för få röster',
  'Ej längre listad',
  'Utredning pågår',
  'Beslut fattat',
] as const

/** Utfall values (ADR 0015), each allowed only with Status Beslut fattat. */
export const UTFALL_TARGETS = [
  'Genomförs',
  'Genomförs delvis',
  'Tas med i framtida planering',
  'Genomförs ej',
] as const

/** A Status an operator may map a raw label to. */
export type MappingTarget = (typeof AVSLUTADE_MAPPING_TARGETS)[number]

/** One of the four Utfall. */
export type UtfallValue = (typeof UTFALL_TARGETS)[number]

/** The one Status an Utfall may stand beside (ADR 0015). */
export const STATUS_ALLOWING_UTFALL: MappingTarget = 'Beslut fattat'

/** Whether a Status is one an operator may map to — not a legacy value such as Röstning pågår. */
export function isMappingTarget(status: string): status is MappingTarget {
  return (AVSLUTADE_MAPPING_TARGETS as readonly string[]).includes(status)
}

export function getAdminSecret(): string | null {
  const value = sessionStorage.getItem(ADMIN_SECRET_KEY)
  return value && value.trim() ? value : null
}

export function setAdminSecret(secret: string): void {
  sessionStorage.setItem(ADMIN_SECRET_KEY, secret)
}

export async function apiAdminMunicipalities(
  secret: string | null = getAdminSecret(),
): Promise<OpsMunicipality[]> {
  const headers: Record<string, string> = {}
  if (secret) headers.Authorization = `Bearer ${secret}`
  const res = await fetch(`${BASE_URL}/api/admin/municipalities`, { headers })
  if (!res.ok) throw await readError(res)
  return res.json()
}

/**
 * Stage a Kommun: save its feeds, mirror its Förslag, and get back the
 * estimated Tröskel. It never makes the Kommun Ansluten — `apiAdminConfirmKommun`
 * does that (ADR 0010).
 *
 * The route is still `/connect`, which is the whole act's name; this is its
 * first half. No Tröskel goes in the body — the number belongs to confirm,
 * where a person states it.
 */
export async function apiAdminStageKommun(
  safeName: string,
  body: {
    base_url: string
    service_id: string
    active_feed_path?: string
    archived_feed_path?: string
  },
  secret: string | null = getAdminSecret(),
): Promise<ConnectKommunResult> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  }
  if (secret) headers.Authorization = `Bearer ${secret}`
  const res = await fetch(`${BASE_URL}/api/admin/municipalities/${encodeURIComponent(safeName)}/connect`, {
    method: 'POST',
    headers,
    body: JSON.stringify(body),
  })
  if (!res.ok) throw await readError(res)
  return res.json()
}

/**
 * Confirm a staged Kommun: state its Tröskel and make it Ansluten.
 *
 * The Tröskel is required, because confirming *is* the operator saying what
 * the number is — accepting the estimate or overriding it.
 */
export async function apiAdminConfirmKommun(
  safeName: string,
  troskel: number,
  secret: string | null = getAdminSecret(),
): Promise<OpsMunicipality> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  }
  if (secret) headers.Authorization = `Bearer ${secret}`
  const res = await fetch(`${BASE_URL}/api/admin/municipalities/${encodeURIComponent(safeName)}/confirm`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ troskel }),
  })
  if (!res.ok) throw await readError(res)
  return res.json()
}

const DECISION_MAPPINGS_URL = `${BASE_URL}/api/admin/decision-mappings`

function decisionWorkspaceUrl(municipalitySafeName: string): string {
  return `${DECISION_MAPPINGS_URL}/${encodeURIComponent(municipalitySafeName)}`
}

export async function apiAdminDecisionWorkspace(
  municipalitySafeName: string,
  secret: string | null = getAdminSecret(),
): Promise<OpsDecisionWorkspace> {
  const res = await fetch(decisionWorkspaceUrl(municipalitySafeName), {
    headers: opsHeaders(secret),
  })
  if (!res.ok) throw await readError(res)
  return res.json()
}

/** Granska: what the drafts would do. The backend writes nothing. */
export async function apiAdminPreviewDecisionDrafts(
  municipalitySafeName: string,
  drafts: OpsDecisionDraft[],
  secret: string | null = getAdminSecret(),
): Promise<OpsDecisionPreview> {
  const res = await fetch(`${decisionWorkspaceUrl(municipalitySafeName)}/preview`, {
    method: 'POST',
    headers: opsHeaders(secret, true),
    body: JSON.stringify({ drafts }),
  })
  if (!res.ok) throw await readError(res)
  return res.json()
}

/** Spara: every draft in one transaction, or none. Answers with the workspace. */
export async function apiAdminSaveDecisionDrafts(
  municipalitySafeName: string,
  drafts: OpsDecisionDraft[],
  secret: string | null = getAdminSecret(),
): Promise<OpsDecisionWorkspace> {
  const res = await fetch(`${decisionWorkspaceUrl(municipalitySafeName)}/save`, {
    method: 'POST',
    headers: opsHeaders(secret, true),
    body: JSON.stringify({ drafts }),
  })
  if (!res.ok) throw await readError(res)
  return res.json()
}

/** Every label flagged "behöver nytt värde", across all Kommuner. */
export async function apiAdminFlaggedDecisionMappings(
  secret: string | null = getAdminSecret(),
): Promise<OpsFlaggedMappings> {
  const res = await fetch(`${DECISION_MAPPINGS_URL}/flagged`, { headers: opsHeaders(secret) })
  if (!res.ok) throw await readError(res)
  return res.json()
}

/**
 * One blind annotation card, and the whole of it: an opaque id, the title and
 * the opening text. Nothing on it names the Kommun, Göteborg's Gäller label,
 * the current Ämne, the Status or the Utfall — the operator judges blind — and
 * a re-check looks exactly like a new card. The Ämne and Förslagstyp queues
 * serve the same card. `contracts/ops-payload.generated.json` pins this shape
 * (ADR 0012).
 */
export type BlindAnnotationCard = {
  proposal_id: string
  title: string
  text: string
}

/** Answers given, not Förslag: nothing that could tell a re-check apart. */
export type BlindAnnotationProgress = {
  labelled: number
  skipped: number
}

/**
 * What every route of a blind annotation queue answers with. `card` is null
 * when nothing is left; `labels` is the queue's vocabulary in key order.
 */
export type BlindAnnotationState = {
  card: BlindAnnotationCard | null
  labels: string[]
  progress: BlindAnnotationProgress
}

/**
 * One answer. `shown_title`/`shown_text` echo exactly what the card displayed,
 * so the label stays tied to the text it was made on.
 */
export type BlindAnnotationAnswer = {
  proposal_id: string
  outcome: 'labelled' | 'skipped'
  label: string | null
  unsure: boolean
  note: string | null
  shown_title: string
  shown_text: string
}

/** The Ämnesannotering queue's state: the blind shape, labelled with Ämnen. */
export type AmneAnnotationState = BlindAnnotationState

const AMNE_ANNOTATIONS_URL = `${BASE_URL}/api/admin/amne-annotations`

function opsHeaders(secret: string | null, json = false): Record<string, string> {
  const headers: Record<string, string> = {}
  if (json) headers['Content-Type'] = 'application/json'
  if (secret) headers.Authorization = `Bearer ${secret}`
  return headers
}

/** The three requests every blind annotation queue answers, at its own URL. */
async function annotationNext(url: string, secret: string | null): Promise<BlindAnnotationState> {
  const res = await fetch(`${url}/next`, { headers: opsHeaders(secret) })
  if (!res.ok) throw await readError(res)
  return res.json()
}

async function annotationAnswer(
  url: string,
  answer: BlindAnnotationAnswer,
  secret: string | null,
): Promise<BlindAnnotationState> {
  const res = await fetch(url, {
    method: 'POST',
    headers: opsHeaders(secret, true),
    body: JSON.stringify(answer),
  })
  if (!res.ok) throw await readError(res)
  return res.json()
}

async function annotationUndo(url: string, secret: string | null): Promise<BlindAnnotationState> {
  const res = await fetch(`${url}/undo`, { method: 'POST', headers: opsHeaders(secret) })
  if (!res.ok) throw await readError(res)
  return res.json()
}

export async function apiAdminAmneAnnotationNext(
  secret: string | null = getAdminSecret(),
): Promise<AmneAnnotationState> {
  return annotationNext(AMNE_ANNOTATIONS_URL, secret)
}

/** Record an answer; the response is the next card. */
export async function apiAdminAmneAnnotationAnswer(
  answer: BlindAnnotationAnswer,
  secret: string | null = getAdminSecret(),
): Promise<AmneAnnotationState> {
  return annotationAnswer(AMNE_ANNOTATIONS_URL, answer, secret)
}

/** Remove the most recent answer; the response serves that Förslag again. */
export async function apiAdminAmneAnnotationUndo(
  secret: string | null = getAdminSecret(),
): Promise<AmneAnnotationState> {
  return annotationUndo(AMNE_ANNOTATIONS_URL, secret)
}

/**
 * The Förslagstyp queue: the same blind card, answers and progress as
 * Ämnesannotering, asking what kind of submission the Förslag is instead.
 * `labels` is always E-förslag, Synpunkt, Felanmälan, Fråga, in the order of
 * keys 1–4; the card carries no Status or Utfall. Pinned by
 * `contracts/ops-payload.generated.json` like the Ämne payloads (ADR 0012).
 */
export type ForslagstypAnnotationState = BlindAnnotationState

const FORSLAGSTYP_ANNOTATIONS_URL = `${BASE_URL}/api/admin/forslagstyp-annotations`

export async function apiAdminForslagstypAnnotationNext(
  secret: string | null = getAdminSecret(),
): Promise<ForslagstypAnnotationState> {
  return annotationNext(FORSLAGSTYP_ANNOTATIONS_URL, secret)
}

/** Record a Förslagstyp answer; the response is the next card. */
export async function apiAdminForslagstypAnnotationAnswer(
  answer: BlindAnnotationAnswer,
  secret: string | null = getAdminSecret(),
): Promise<ForslagstypAnnotationState> {
  return annotationAnswer(FORSLAGSTYP_ANNOTATIONS_URL, answer, secret)
}

/** Remove the most recent Förslagstyp answer; the response serves that Förslag again. */
export async function apiAdminForslagstypAnnotationUndo(
  secret: string | null = getAdminSecret(),
): Promise<ForslagstypAnnotationState> {
  return annotationUndo(FORSLAGSTYP_ANNOTATIONS_URL, secret)
}
