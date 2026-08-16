import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  apiAdminMunicipalities,
  getAdminSecret,
  setAdminSecret,
} from './adminApi'

describe('admin secret storage', () => {
  beforeEach(() => {
    sessionStorage.clear()
    localStorage.clear()
  })

  afterEach(() => {
    sessionStorage.clear()
    localStorage.clear()
  })

  it('keeps the pasted secret in sessionStorage, not localStorage', () => {
    setAdminSecret('ops-secret')

    expect(getAdminSecret()).toBe('ops-secret')
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBeGreaterThan(0)
  })
})

describe('apiAdminMunicipalities', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    sessionStorage.clear()
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    sessionStorage.clear()
    vi.unstubAllGlobals()
  })

  it('sends the stored secret as a Bearer token', async () => {
    setAdminSecret('ops-secret')
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => [],
    })

    await apiAdminMunicipalities()

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toContain('/api/admin/municipalities')
    expect(init.headers.Authorization).toBe('Bearer ops-secret')
  })
})
