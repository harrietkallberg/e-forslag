import { getUserId } from './userId'
import { canonicalMunicipalitySafeName } from './municipalitySafeName'

// Set VITE_API_BASE_URL in frontend/.env.local (or .env) for the backend API URL. Vite loads .env.local automatically.
const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string) || 'http://localhost:3000'

export async function apiProposals(params?: {
  municipality_safe_name?: string
  limit?: number
  /** When true, include Avslutade as well as Aktiva. Default remains Aktiva-only. */
  include_avslutade?: boolean
}): Promise<unknown[]> {
  const searchParams = new URLSearchParams()
  if (params?.municipality_safe_name)
    searchParams.set(
      'municipality_safe_name',
      canonicalMunicipalitySafeName(params.municipality_safe_name),
    )
  if (params?.limit != null) searchParams.set('limit', String(params.limit))
  if (params?.include_avslutade) searchParams.set('include_avslutade', 'true')
  const qs = searchParams.toString()
  const url = `${BASE_URL}/api/proposals${qs ? `?${qs}` : ''}`
  const res = await fetch(url)
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error((err as { error?: string }).error || res.statusText)
  }
  return res.json()
}

export async function apiMunicipalities(): Promise<unknown[]> {
  const res = await fetch(`${BASE_URL}/api/municipalities`)
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error((err as { error?: string }).error || res.statusText)
  }
  return res.json()
}

/** Record Efterfrågan for a non-Ansluten Hemkommun (distinct anonymous client token). */
export async function apiRecordEfterfragan(params: {
  municipality_safe_name: string
}): Promise<{ recorded: boolean }> {
  const res = await fetch(`${BASE_URL}/api/efterfragan`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Client-Token': getUserId(),
    },
    body: JSON.stringify({
      municipality_safe_name: canonicalMunicipalitySafeName(params.municipality_safe_name),
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error((err as { error?: string }).error || res.statusText)
  }
  return res.json() as Promise<{ recorded: boolean }>
}
