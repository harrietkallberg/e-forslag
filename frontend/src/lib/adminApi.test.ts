import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  AdminApiError,
  apiAdminConfirmKommun,
  apiAdminDecisionWorkspace,
  apiAdminMunicipalities,
  apiAdminStageKommun,
  extractFeedPath,
  extractServiceId,
  getAdminSecret,
  setAdminSecret,
  type OpsMunicipality,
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

describe('extractServiceId', () => {
  it('reads the service id from a standard feed URL', () => {
    const kommun: OpsMunicipality = {
      municipality_code: 2080,
      safe_name: 'falun-2080',
      proper_name: 'Falun',
      in_system: true,
      base_url: 'https://sjalvservice.falun.se/forslag/',
      active_url: 'https://sjalvservice.falun.se/forslag/activedata/99',
      archived_url: 'https://sjalvservice.falun.se/forslag/archiveddata/99',
      staged_at: null,
      staged_synced_at: null,
      staging_age_hours: null,
      staging_expires_at: null,
      staged_prior_in_system: null,
      voting_threshold: null,
      voting_threshold_manually_verified: false,
    }

    expect(extractServiceId(kommun)).toBe('99')
    expect(extractFeedPath(kommun.active_url, kommun.base_url, 'activedata')).toBe('activedata')
  })

  it('reads nested custom feed paths', () => {
    expect(
      extractFeedPath(
        'https://example.se/forslag/feeds/activeproposaldata/42',
        'https://example.se/forslag/',
        'activedata',
      ),
    ).toBe('feeds/activeproposaldata')
  })
})

describe('apiAdminStageKommun', () => {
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

  it('sends configurable feed paths to the connect route', async () => {
    setAdminSecret('ops-secret')
    fetchMock.mockResolvedValue({ ok: true, json: async () => ({}) })

    await apiAdminStageKommun('malmo-1280', {
      base_url: 'https://example.se/forslag/',
      service_id: '42',
      active_feed_path: 'activeproposaldata',
      archived_feed_path: 'archivedproposaldata',
    })

    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toContain('/api/admin/municipalities/malmo-1280/connect')
    const body = JSON.parse(init.body)
    expect(body.active_feed_path).toBe('activeproposaldata')
    expect(body.archived_feed_path).toBe('archivedproposaldata')
  })

  it('sends no Tröskel: staging never states one', async () => {
    setAdminSecret('ops-secret')
    fetchMock.mockResolvedValue({ ok: true, json: async () => ({}) })

    await apiAdminStageKommun('malmo-1280', {
      base_url: 'https://example.se/forslag/',
      service_id: '42',
    })

    const body = JSON.parse(fetchMock.mock.calls[0][1].body)
    expect(body).not.toHaveProperty('voting_threshold')
    expect(body).not.toHaveProperty('voting_threshold_manually_verified')
    expect(body).not.toHaveProperty('troskel')
  })
})

describe('apiAdminConfirmKommun', () => {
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

  it('states the operator’s Tröskel on the confirm route', async () => {
    setAdminSecret('ops-secret')
    fetchMock.mockResolvedValue({ ok: true, json: async () => ({ in_system: true }) })

    await apiAdminConfirmKommun('malmo-1280', 140)

    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toContain('/api/admin/municipalities/malmo-1280/confirm')
    expect(init.method).toBe('POST')
    expect(init.headers.Authorization).toBe('Bearer ops-secret')
    expect(JSON.parse(init.body)).toEqual({ troskel: 140 })
  })

  it('carries the refusal status, so the page can tell 400 from 409', async () => {
    setAdminSecret('ops-secret')
    fetchMock.mockResolvedValue({
      ok: false,
      status: 409,
      statusText: 'Conflict',
      json: async () => ({ error: 'Staging expired and its Förslag were discarded' }),
    })

    const refusal = await apiAdminConfirmKommun('malmo-1280', 140).catch((err: unknown) => err)

    expect(refusal).toBeInstanceOf(AdminApiError)
    expect((refusal as AdminApiError).status).toBe(409)
    expect((refusal as AdminApiError).message).toMatch(/expired/i)
  })
})

describe('apiAdminDecisionWorkspace', () => {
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

  it('loads the decision mapping workspace for a Kommun', async () => {
    setAdminSecret('ops-secret')
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({ mappings: [], unmapped: ['Beslutad'] }),
    })

    const workspace = await apiAdminDecisionWorkspace('falun-2080')

    expect(workspace.unmapped).toEqual(['Beslutad'])
    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toContain('/api/admin/decision-mappings/falun-2080')
    expect(init.headers.Authorization).toBe('Bearer ops-secret')
  })
})
