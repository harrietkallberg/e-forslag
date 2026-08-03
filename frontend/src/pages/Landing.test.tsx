import { render, screen, waitFor, within } from '@testing-library/react'
import { fireEvent } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MunicipalityProvider } from '../contexts/MunicipalityContext'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import * as api from '../lib/api'
import Explore from './Explore'
import Landing from './Landing'

vi.mock('../lib/api', () => ({
  apiProposals: vi.fn(),
  apiMunicipalities: vi.fn(),
  apiRecordEfterfragan: vi.fn(),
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
            <Route path="/startsida" element={<Landing />} />
            <Route path="/utforska" element={<Explore />} />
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
        municipality_code: 2080,
        safe_name: 'falun',
        proper_name: 'Falun',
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
    vi.mocked(api.apiRecordEfterfragan).mockReset()
    vi.mocked(api.apiRecordEfterfragan).mockResolvedValue({ recorded: true })
  })

  it('redirects / to Kommunsida when Hemkommun is already set', async () => {
    localStorage.setItem('hemkommun', 'falun')
    localStorage.setItem('hemkommunProper', 'Falun')

    renderLanding('/')

    await waitFor(() => {
      expect(screen.getByTestId('kommunsida')).toBeInTheDocument()
    })
  })

  it('keeps /startsida as Startsida without clearing Hemkommun', async () => {
    localStorage.setItem('hemkommun', 'falun')
    localStorage.setItem('hemkommunProper', 'Falun')

    renderLanding('/startsida')

    expect(await screen.findByPlaceholderText(/sök din kommun/i)).toBeInTheDocument()
    expect(screen.queryByTestId('kommunsida')).not.toBeInTheDocument()
    expect(localStorage.getItem('hemkommun')).toBe('falun')
    expect(localStorage.getItem('hemkommunProper')).toBe('Falun')
  })

  it('sets Hemkommun from search and opens Kommunsida', async () => {
    renderLanding('/')

    const input = await screen.findByPlaceholderText(/sök din kommun/i)
    fireEvent.change(input, { target: { value: 'Fal' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Falun' }))

    await waitFor(() => {
      expect(screen.getByTestId('kommunsida')).toBeInTheDocument()
    })
    expect(localStorage.getItem('hemkommun')).toBe('falun')
    expect(localStorage.getItem('hemkommunProper')).toBe('Falun')
  })

  it('offers non-Anslutna kommuner in search as Hemkommun candidates', async () => {
    renderLanding('/')

    const input = await screen.findByPlaceholderText(/sök din kommun/i)
    fireEvent.change(input, { target: { value: 'Malmö' } })

    expect(await screen.findByRole('button', { name: 'Malmö' })).toBeInTheDocument()
  })

  it('records Efterfrågan when setting a non-Ansluten Hemkommun', async () => {
    renderLanding('/')

    const input = await screen.findByPlaceholderText(/sök din kommun/i)
    fireEvent.change(input, { target: { value: 'Malmö' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Malmö' }))

    await waitFor(() => {
      expect(api.apiRecordEfterfragan).toHaveBeenCalledWith(
        expect.objectContaining({ municipality_safe_name: 'malmo' }),
      )
    })
    expect(localStorage.getItem('hemkommun')).toBe('malmo')
  })

  it('does not record Efterfrågan when setting an Ansluten Hemkommun', async () => {
    renderLanding('/')

    const input = await screen.findByPlaceholderText(/sök din kommun/i)
    fireEvent.change(input, { target: { value: 'Fal' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Falun' }))

    await waitFor(() => {
      expect(screen.getByTestId('kommunsida')).toBeInTheDocument()
    })
    expect(api.apiRecordEfterfragan).not.toHaveBeenCalled()
  })
})

describe('Startsida trending (#23)', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.mocked(api.apiMunicipalities).mockResolvedValue([
      {
        municipality_code: 2180,
        safe_name: 'gavle',
        proper_name: 'Gävle',
        in_system: true,
        path: 'M0 0',
        lamnalank: 'https://gavle.example/e-forslag/lamna',
      },
    ])
    vi.mocked(api.apiProposals).mockResolvedValue([
      {
        id: 'trend-1',
        municipality_safe_name: 'gavle',
        matter_id: 'm-trend',
        title: 'Offentliga schackbord i Seminarieparken',
        description: 'Placera schackbord i parken för allmänheten.',
        votes: 120,
        voting_active: true,
      },
    ])
    vi.mocked(api.apiRecordEfterfragan).mockReset()
  })

  it('opening a trending Förslag goes to Hela Sverige with that Förslag open', async () => {
    renderLanding('/')

    const cards = await screen.findAllByRole('button', {
      name: /Offentliga schackbord i Seminarieparken/i,
    })
    fireEvent.click(cards[0])

    const detail = await screen.findByRole('region', { name: /detalj|förslag/i })
    expect(
      within(detail).getByText(/Placera schackbord i parken/i),
    ).toBeInTheDocument()
    expect(screen.getByRole('searchbox', { name: /sök/i })).toBeInTheDocument()
    expect(screen.queryByTestId('kommunsida')).not.toBeInTheDocument()
    expect(localStorage.getItem('hemkommun')).toBeNull()
  })

  it('trending CTA opens Hela Sverige without writing Hemkommun', async () => {
    renderLanding('/')

    fireEvent.click(
      await screen.findByRole('button', { name: /utforska alla förslag i sverige/i }),
    )

    expect(await screen.findByRole('searchbox', { name: /sök/i })).toBeInTheDocument()
    expect(screen.queryByTestId('kommunsida')).not.toBeInTheDocument()
    expect(localStorage.getItem('hemkommun')).toBeNull()
  })

  it('shows Ämne on trending cards when present', async () => {
    vi.mocked(api.apiProposals).mockResolvedValue([
      {
        id: 'trend-1',
        municipality_safe_name: 'gavle',
        matter_id: 'm-trend',
        title: 'Offentliga schackbord i Seminarieparken',
        description: 'Placera schackbord i parken för allmänheten.',
        votes: 120,
        voting_active: true,
        amne: 'Kultur och fritid',
      },
    ])

    renderLanding('/')

    const cards = await screen.findAllByRole('button', {
      name: /Offentliga schackbord i Seminarieparken/i,
    })
    expect(within(cards[0]).getByText('Kultur och fritid')).toBeInTheDocument()
  })

  it('omits Ämne on trending cards when absent', async () => {
    renderLanding('/')

    const cards = await screen.findAllByRole('button', {
      name: /Offentliga schackbord i Seminarieparken/i,
    })
    expect(within(cards[0]).queryByText(/kultur|trafik|skola/i)).not.toBeInTheDocument()
  })
})
