import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MunicipalityProvider } from '../contexts/MunicipalityContext'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import * as api from '../lib/api'
import Explore from './Explore'

vi.mock('../lib/api', () => ({
  apiProposals: vi.fn(),
  apiMunicipalities: vi.fn(),
}))

/** Ansluten fixture — Hemkommun in Omföreslå cases. */
const falunProposal = {
  id: 'p1',
  municipality_safe_name: 'falun',
  matter_id: 'm1',
  title: 'Fler cykelbanor längs Åsgatan',
  description: 'Bygg cykelbanor genom centrum.',
  votes: 12,
  voting_active: true,
}

/** Ansluten fixture — foreign Förslag browsed on Hela Sverige. */
const gavleProposal = {
  id: 'p2',
  municipality_safe_name: 'gavle',
  matter_id: 'm2',
  title: 'Bevara äldre träd i Boulognerskogen',
  description: 'Kommunen bör inte fälla friska träd.',
  votes: 40,
  voting_active: true,
}

const falunMunicipality = {
  municipality_code: 2080,
  safe_name: 'falun',
  proper_name: 'Falun',
  in_system: true,
  path: null,
  lamnalank: 'https://falun.example/e-forslag/lamna',
}

const gavleMunicipality = {
  municipality_code: 2180,
  safe_name: 'gavle',
  proper_name: 'Gävle',
  in_system: true,
  path: null,
  lamnalank: 'https://gavle.example/e-forslag/lamna',
}

function renderExplore(path = '/utforska') {
  return render(
    <ThemeProvider>
      <MunicipalityProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/utforska" element={<Explore />} />
            <Route path="/forslag/:municipality_safe_name" element={<div>Kommunsida</div>} />
            <Route path="/" element={<div>Startsida</div>} />
          </Routes>
        </MemoryRouter>
      </MunicipalityProvider>
    </ThemeProvider>,
  )
}

describe('Hela Sverige browse (#21)', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.mocked(api.apiProposals).mockResolvedValue([falunProposal, gavleProposal])
    vi.mocked(api.apiMunicipalities).mockResolvedValue([
      falunMunicipality,
      gavleMunicipality,
    ])
  })

  it('lists Förslag from Anslutna kommuner across the country', async () => {
    renderExplore()

    await waitFor(() => {
      expect(screen.getByText('Fler cykelbanor längs Åsgatan')).toBeInTheDocument()
    })
    expect(screen.getByText('Bevara äldre träd i Boulognerskogen')).toBeInTheDocument()
    expect(screen.getByText('Falun')).toBeInTheDocument()
    expect(screen.getByText('Gavle')).toBeInTheDocument()
  })

  it('lets the visitor search Förslag on Hela Sverige', async () => {
    renderExplore()

    await screen.findByText('Fler cykelbanor längs Åsgatan')

    const search = screen.getByRole('searchbox', { name: /sök/i })
    fireEvent.change(search, { target: { value: 'Boulognerskogen' } })

    expect(screen.getByText('Bevara äldre träd i Boulognerskogen')).toBeInTheDocument()
    expect(screen.queryByText('Fler cykelbanor längs Åsgatan')).not.toBeInTheDocument()
  })

  it('shows Förslag detail on Hela Sverige without opening another Kommunsida', async () => {
    renderExplore()

    fireEvent.click(await screen.findByText('Bevara äldre träd i Boulognerskogen'))

    const detail = await screen.findByRole('region', { name: /detalj|förslag/i })
    expect(within(detail).getByText(/Kommunen bör inte fälla friska träd/i)).toBeInTheDocument()
    expect(screen.queryByText('Kommunsida')).not.toBeInTheDocument()
    // Still on Hela Sverige: national list/search chrome remains available
    expect(screen.getByRole('searchbox', { name: /sök/i })).toBeInTheDocument()
  })

  it('does not write Hemkommun when browsing Hela Sverige', async () => {
    renderExplore()

    await screen.findByText('Fler cykelbanor längs Åsgatan')
    fireEvent.click(screen.getByText('Bevara äldre träd i Boulognerskogen'))

    expect(localStorage.getItem('hemkommun')).toBeNull()
    expect(localStorage.getItem('hemkommunProper')).toBeNull()
  })
})

describe('Hela Sverige Omföreslå (#21)', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.mocked(api.apiProposals).mockResolvedValue([gavleProposal])
    vi.mocked(api.apiMunicipalities).mockResolvedValue([
      falunMunicipality,
      gavleMunicipality,
    ])
    vi.stubGlobal(
      'open',
      vi.fn(() => null),
    )
    Object.assign(navigator, {
      clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
    })
  })

  it('Omföreslå copies title and text, shows Hemkommun, and opens that Lämnalänk', async () => {
    localStorage.setItem('hemkommun', 'falun')
    localStorage.setItem('hemkommunProper', 'Falun')

    renderExplore()

    fireEvent.click(await screen.findByRole('button', { name: /omföreslå/i }))

    const confirm = await screen.findByRole('dialog')
    expect(confirm).toHaveTextContent('Falun')
    expect(confirm).toHaveTextContent(/lämnalänk|lämna ett förslag|öppnar/i)

    fireEvent.click(screen.getByRole('button', { name: /fortsätt|bekräfta|öppna/i }))

    await waitFor(() => {
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
        expect.stringContaining('Bevara äldre träd i Boulognerskogen'),
      )
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
        expect.stringContaining('Kommunen bör inte fälla friska träd.'),
      )
      expect(vi.mocked(window.open).mock.calls[0]?.[0]).toBe(
        'https://falun.example/e-forslag/lamna',
      )
    })
  })

  it('prompts to set Hemkommun before Omföreslå when home is unset', async () => {
    renderExplore()

    fireEvent.click(await screen.findByRole('button', { name: /omföreslå/i }))

    const prompt = await screen.findByRole('dialog')
    expect(prompt).toHaveTextContent(/hemkommun|välj kommun|sätt hemkommun/i)
    expect(prompt).not.toHaveTextContent(/fortsätt|öppnar lämnalänk/i)

    expect(window.open).not.toHaveBeenCalled()
    expect(navigator.clipboard.writeText).not.toHaveBeenCalled()
  })

  it('explains missing Lämnalänk when Hemkommun is set but has none (#35)', async () => {
    localStorage.setItem('hemkommun', 'falun')
    localStorage.setItem('hemkommunProper', 'Falun')
    vi.mocked(api.apiMunicipalities).mockResolvedValue([
      { ...falunMunicipality, lamnalank: null },
      gavleMunicipality,
    ])

    renderExplore()

    fireEvent.click(await screen.findByRole('button', { name: /omföreslå/i }))

    const prompt = await screen.findByRole('dialog')
    expect(prompt).toHaveTextContent(/lämnalänk/i)
    expect(prompt).toHaveTextContent(/växlare|switcher/i)
    expect(prompt).not.toHaveTextContent(/välj hemkommun först|sätt hemkommun/i)
    expect(prompt).not.toHaveTextContent(/fortsätt|öppnar lämnalänk/i)

    expect(window.open).not.toHaveBeenCalled()
    expect(navigator.clipboard.writeText).not.toHaveBeenCalled()
  })
})
