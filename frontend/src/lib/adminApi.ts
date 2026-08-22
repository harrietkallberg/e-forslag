import { canonicalMunicipalitySafeName, GBG_MUNICIPALITY_SAFE_NAME } from './municipalitySafeName'

const ADMIN_SECRET_KEY = 'fancy-cat-ops-secret'
const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string) || 'http://localhost:3000'

export type OpsMunicipality = {
  municipality_code: number
  safe_name: string
  proper_name: string
  in_system: boolean
  base_url: string | null
  active_url: string | null
  archived_url: string | null
  voting_threshold: number | null
  voting_threshold_manually_verified: boolean
  has_unmapped_decisions?: boolean
}

export type ConnectKommunResult = OpsMunicipality & {
  sync_error?: string
  threshold_inference?: 'success' | 'fail'
  inferred_voting_threshold?: number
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
  progress_num: number | null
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
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error((err as { error?: string }).error || res.statusText)
  }
  return res.json()
}

export async function apiAdminConnectKommun(
  safeName: string,
  body: {
    base_url: string
    service_id: string
    active_feed_path?: string
    archived_feed_path?: string
    voting_threshold?: number | null
    voting_threshold_manually_verified?: boolean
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
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error((err as { error?: string }).error || res.statusText)
  }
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
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error((err as { error?: string }).error || res.statusText)
  }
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
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error((err as { error?: string }).error || res.statusText)
  }
  return res.json()
}
