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
  /** Added by the list route only; connect and confirm do not send it. */
  has_unmapped_decisions?: boolean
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
 * A refused ops request, carrying the status, so the page can tell a Tröskel
 * the server rejects (400) from a staging that can no longer be confirmed
 * (409) without matching on the server's prose.
 */
export class AdminApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'AdminApiError'
    this.status = status
  }
}

async function readError(res: Response): Promise<AdminApiError> {
  const body = await res.json().catch(() => ({ error: res.statusText }))
  return new AdminApiError((body as { error?: string }).error || res.statusText, res.status)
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

export type OpsDecisionMapping = {
  raw_decision: string
  standardized_decision: string
}

export type OpsDecisionWorkspace = {
  mappings: OpsDecisionMapping[]
  unmapped: string[]
}

/** Avslutade Status values operators may map to (ADR 0005). Röstning pågår is excluded. */
export const AVSLUTADE_MAPPING_TARGETS = [
  'Avvisat utan publicering',
  'Utreds ej, för få röster',
  'Ej längre listad',
  'Genomförs ej',
  'Utredning pågår',
  'Beslut fattat',
  'Genomförs',
] as const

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

export async function apiAdminDecisionWorkspace(
  municipalitySafeName: string,
  secret: string | null = getAdminSecret(),
): Promise<OpsDecisionWorkspace> {
  const headers: Record<string, string> = {}
  if (secret) headers.Authorization = `Bearer ${secret}`
  const res = await fetch(
    `${BASE_URL}/api/admin/decision-mappings/${encodeURIComponent(municipalitySafeName)}`,
    { headers },
  )
  if (!res.ok) throw await readError(res)
  return res.json()
}

export async function apiAdminUpsertDecisionMapping(
  municipalitySafeName: string,
  rawDecision: string,
  standardizedDecision: string,
  secret: string | null = getAdminSecret(),
): Promise<OpsDecisionWorkspace> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  }
  if (secret) headers.Authorization = `Bearer ${secret}`
  const res = await fetch(
    `${BASE_URL}/api/admin/decision-mappings/${encodeURIComponent(municipalitySafeName)}`,
    {
      method: 'PUT',
      headers,
      body: JSON.stringify({
        raw_decision: rawDecision,
        standardized_decision: standardizedDecision,
      }),
    },
  )
  if (!res.ok) throw await readError(res)
  return res.json()
}
