import { afterEach, describe, expect, it, vi } from 'vitest'
import { searchProposals } from './api'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('searchProposals', () => {
  it('sends the search as given', async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => [] })
    vi.stubGlobal('fetch', fetchMock)

    await searchProposals(new URLSearchParams({ q: 'gång & cykel' }).toString())

    const url = new URL(fetchMock.mock.calls[0][0] as string)
    expect(url.pathname).toBe('/api/proposals/search')
    expect(url.searchParams.get('q')).toBe('gång & cykel')
  })

  it('throws the API error message', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: false, statusText: 'x', json: async () => ({ error: 'nere' }) }),
    )
    await expect(searchProposals('q=cykel')).rejects.toThrow('nere')
  })
})
