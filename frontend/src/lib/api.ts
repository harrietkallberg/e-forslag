// Set VITE_API_BASE_URL in frontend/.env.local (or .env) for the backend API URL. Vite loads .env.local automatically.
const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string) || 'http://localhost:3000'

function getHeaders(userId?: string): HeadersInit {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  }
  if (userId) {
    headers['X-User-Id'] = userId
  }
  return headers
}

export async function apiProposals(params?: {
  municipality_safe_name?: string
  limit?: number
}): Promise<unknown[]> {
  const searchParams = new URLSearchParams()
  if (params?.municipality_safe_name)
    searchParams.set('municipality_safe_name', params.municipality_safe_name)
  if (params?.limit != null) searchParams.set('limit', String(params.limit))
  const qs = searchParams.toString()
  const url = `${BASE_URL}/api/proposals${qs ? `?${qs}` : ''}`
  const res = await fetch(url)
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error((err as { error?: string }).error || res.statusText)
  }
  return res.json()
}

export async function apiUserProposals(userId: string): Promise<unknown[]> {
  const res = await fetch(`${BASE_URL}/api/user-proposals`, {
    headers: getHeaders(userId),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error((err as { error?: string }).error || res.statusText)
  }
  return res.json()
}

export async function apiCreateUserProposal(
  userId: string,
  body: { title: string; summary: string; municipality?: string }
): Promise<unknown> {
  const res = await fetch(`${BASE_URL}/api/user-proposals`, {
    method: 'POST',
    headers: getHeaders(userId),
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error((err as { error?: string }).error || res.statusText)
  }
  return res.json()
}

export async function apiDeleteUserProposal(userId: string, id: string): Promise<void> {
  const res = await fetch(`${BASE_URL}/api/user-proposals/${encodeURIComponent(id)}`, {
    method: 'DELETE',
    headers: getHeaders(userId),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error((err as { error?: string }).error || res.statusText)
  }
}

export async function apiMunicipalities(): Promise<unknown[]> {
  const res = await fetch(`${BASE_URL}/api/municipalities`)
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error((err as { error?: string }).error || res.statusText)
  }
  return res.json()
}
