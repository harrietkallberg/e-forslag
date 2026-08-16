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
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error((err as { error?: string }).error || res.statusText)
  }
  return res.json()
}
