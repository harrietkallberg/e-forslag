import { render, screen, waitFor } from '@testing-library/react'
import { fireEvent } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MunicipalityProvider } from '../contexts/MunicipalityContext'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import * as api from '../lib/api'
import Landing from './Landing'

vi.mock('../lib/api', () => ({
  apiProposals: vi.fn(),
  apiMunicipalities: vi.fn(),
}))

vi.mock('../components/MunicipalityMap', () => ({
  MunicipalityMap: () => <div data-testid="municipality-map" />,
}))

function renderLanding(initialPath = '/') {
  return render(
    <ThemeProvider>
      <MunicipalityProvider>
        <MemoryRouter initialEntries={[initialPath]}>
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route
              path="/forslag/:municipality_safe_name"
              element={<div data-testid="kommunsida">Kommunsida</div>}
            />
          </Routes>
        </MemoryRouter>
      </MunicipalityProvider>
    </ThemeProvider>,
  )
}

describe('Startsida Hemkommun', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.mocked(api.apiProposals).mockResolvedValue([])
    vi.mocked(api.apiMunicipalities).mockResolvedValue([
      {
        municipality_code: 180,
        safe_name: 'stockholm',
        proper_name: 'Stockholm',
        in_system: true,
        path: 'M0 0',
      },
      {
        municipality_code: 1280,
        safe_name: 'malmo',
        proper_name: 'Malmö',
        in_system: false,
        path: null,
      },
    ])
  })

  it('redirects / to Kommunsida when Hemkommun is already set', async () => {
    localStorage.setItem('hemkommun', 'stockholm')
    localStorage.setItem('hemkommunProper', 'Stockholm')

    renderLanding('/')

    await waitFor(() => {
      expect(screen.getByTestId('kommunsida')).toBeInTheDocument()
    })
  })

  it('sets Hemkommun from search and opens Kommunsida', async () => {
    renderLanding('/')

    const input = await screen.findByPlaceholderText(/sök din kommun/i)
    fireEvent.change(input, { target: { value: 'Stock' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Stockholm' }))

    await waitFor(() => {
      expect(screen.getByTestId('kommunsida')).toBeInTheDocument()
    })
    expect(localStorage.getItem('hemkommun')).toBe('stockholm')
    expect(localStorage.getItem('hemkommunProper')).toBe('Stockholm')
  })

  it('offers non-Anslutna kommuner in search as Hemkommun candidates', async () => {
    renderLanding('/')

    const input = await screen.findByPlaceholderText(/sök din kommun/i)
    fireEvent.change(input, { target: { value: 'Malmö' } })

    expect(await screen.findByRole('button', { name: 'Malmö' })).toBeInTheDocument()
  })
})
