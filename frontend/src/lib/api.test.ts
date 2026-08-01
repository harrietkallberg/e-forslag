import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from './api'

describe('frontend API surface', () => {
  it('exposes proposals and municipalities for the visitor app', () => {
    expect(api).toHaveProperty('apiProposals')
    expect(api).toHaveProperty('apiMunicipalities')
  })

  it('does not expose user-proposal helpers on the visitor client', () => {
    expect(api).not.toHaveProperty('apiUserProposals')
    expect(api).not.toHaveProperty('apiCreateUserProposal')
    expect(api).not.toHaveProperty('apiDeleteUserProposal')
  })
})

describe('apiProposals Avslutade filter', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => [],
    })
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.clearAllMocks()
  })

  it('defaults to Aktiva (does not request Avslutade)', async () => {
    await api.apiProposals({ municipality_safe_name: 'stockholm' })

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const url = String(fetchMock.mock.calls[0][0])
    expect(url).toContain('municipality_safe_name=stockholm')
    expect(url).not.toContain('include_avslutade')
  })

  it('requests Avslutade when include_avslutade is set', async () => {
    await api.apiProposals({
      municipality_safe_name: 'stockholm',
      include_avslutade: true,
    })

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const url = String(fetchMock.mock.calls[0][0])
    expect(url).toContain('include_avslutade=true')
  })
})
