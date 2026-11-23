import type { Kommun, Proposal } from '../types'

// Set VITE_API_BASE_URL in frontend/.env.local (or .env) for the backend API URL. Vite loads .env.local automatically.
const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string) || 'http://localhost:3000'

async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, { signal })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error((err as { error?: string }).error || res.statusText)
  }
  return res.json() as Promise<T>
}

/** Search Förslag; `params` holds any of q, kommun and oppna. */
export function searchProposals(params: string, signal?: AbortSignal): Promise<Proposal[]> {
  return get(`/api/proposals/search?${params}`, signal)
}

/** Every Ansluten kommun, for the Kommun filter. */
export function anslutnaKommuner(signal?: AbortSignal): Promise<Kommun[]> {
  return get('/api/municipalities/anslutna', signal)
}
