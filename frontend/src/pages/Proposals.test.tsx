import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MunicipalityProvider } from '../contexts/MunicipalityContext'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import * as api from '../lib/api'
import Proposals from './Proposals'

vi.mock('../lib/api', () => ({
  apiProposals: vi.fn(),
  apiMunicipalities: vi.fn(),
}))

const mockProposal = {
  id: 'p1',
  municipality_safe_name: 'falun',
  matter_id: 'm1',
  title: 'Fler cykelbanor längs Åsgatan',
  votes: 12,
  voting_active: true,
}

const mockAvslutat = {
  id: 'p2',
  municipality_safe_name: 'falun',
  matter_id: 'm2',
  title: 'Bevara äldre träd i parken',
  description: 'Kommunen bör inte fälla friska träd i stadsparken.',
  votes: 40,
  voting_active: false,
  standardized_decision: 'Avslag',
}

const falunMunicipality = {
  municipality_code: 2080,
  safe_name: 'falun',
  proper_name: 'Falun',
  in_system: true,
  path: null,
  lamnalank: 'https://falun.example/e-forslag/lamna',
}

function renderProposals(path = '/forslag/falun') {
  return render(
    <ThemeProvider>
      <MunicipalityProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/forslag/:municipality_safe_name" element={<Proposals />} />
          </Routes>
        </MemoryRouter>
      </MunicipalityProvider>
    </ThemeProvider>,
  )
}

describe('Proposals Hemkommun browse', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.mocked(api.apiProposals).mockResolvedValue([mockProposal])
    vi.mocked(api.apiMunicipalities).mockResolvedValue([falunMunicipality])
  })

  it('lists Aktiva förslag instead of presenting a swipe deck', async () => {
    renderProposals()

    await waitFor(() => {
      expect(screen.getByRole('list')).toBeInTheDocument()
    })
    expect(screen.getByRole('listitem')).toHaveTextContent('Fler cykelbanor längs Åsgatan')
    expect(screen.queryByRole('button', { name: /ångra|undo/i })).not.toBeInTheDocument()
  })

  it('does not write Hemkommun from the Kommunsida URL', async () => {
    renderProposals('/forslag/falun')

    await waitFor(() => {
      expect(screen.getByRole('list')).toBeInTheDocument()
    })
    expect(localStorage.getItem('hemkommun')).toBeNull()
    expect(localStorage.getItem('hemkommunProper')).toBeNull()
  })

  it('shows normalized Status for Aktiva förslag', async () => {
    renderProposals()

    await waitFor(() => {
      expect(screen.getByRole('listitem')).toBeInTheDocument()
    })
    expect(screen.getByText('Röstning pågår')).toBeInTheDocument()
    expect(screen.queryByText(/Aktiv:\s*Ja/i)).not.toBeInTheDocument()
  })
})

describe('Proposals Lämnalänk, Avslutade, Omföreslå (#25)', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('hemkommun', 'falun')
    localStorage.setItem('hemkommunProper', 'Falun')
    vi.mocked(api.apiProposals).mockResolvedValue([mockProposal])
    vi.mocked(api.apiMunicipalities).mockResolvedValue([falunMunicipality])
    vi.stubGlobal(
      'open',
      vi.fn(() => null),
    )
    Object.assign(navigator, {
      clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
    })
  })

  it('offers Lämna ett förslag via Hemkommun Lämnalänk', async () => {
    renderProposals()

    const link = await screen.findByRole('link', { name: /lämna ett förslag/i })
    expect(link).toHaveAttribute('href', 'https://falun.example/e-forslag/lamna')
  })

  it('defaults to Aktiva and can include Avslutade', async () => {
    renderProposals()

    await waitFor(() => {
      expect(api.apiProposals).toHaveBeenCalledWith(
        expect.objectContaining({
          municipality_safe_name: 'falun',
        }),
      )
    })
    expect(api.apiProposals).toHaveBeenCalledWith(
      expect.not.objectContaining({ include_avslutade: true }),
    )

    const includeControl = await screen.findByRole('checkbox', {
      name: /avslutade/i,
    })
    fireEvent.click(includeControl)

    await waitFor(() => {
      expect(api.apiProposals).toHaveBeenCalledWith(
        expect.objectContaining({
          municipality_safe_name: 'falun',
          include_avslutade: true,
        }),
      )
    })
  })

  it('Omföreslå copies title and text, shows Hemkommun, and opens Lämnalänk', async () => {
    vi.mocked(api.apiProposals).mockImplementation(async (params) => {
      if (params?.include_avslutade) return [mockProposal, mockAvslutat]
      return [mockProposal]
    })

    renderProposals()

    fireEvent.click(await screen.findByRole('checkbox', { name: /avslutade/i }))

    await waitFor(() => {
      expect(screen.getByText('Bevara äldre träd i parken')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: /omföreslå/i }))

    const confirm = await screen.findByRole('dialog')
    expect(confirm).toHaveTextContent('Falun')
    expect(confirm).toHaveTextContent(/lämnalänk|lämna ett förslag|öppnar/i)

    fireEvent.click(screen.getByRole('button', { name: /fortsätt|bekräfta|öppna/i }))

    await waitFor(() => {
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
        expect.stringContaining('Bevara äldre träd i parken'),
      )
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
        expect.stringContaining('Kommunen bör inte fälla friska träd i stadsparken.'),
      )
      expect(vi.mocked(window.open).mock.calls[0]?.[0]).toBe(
        'https://falun.example/e-forslag/lamna',
      )
    })
  })

  it('lets the visitor dismiss Omföreslå without opening Lämnalänk', async () => {
    vi.mocked(api.apiProposals).mockImplementation(async (params) => {
      if (params?.include_avslutade) return [mockAvslutat]
      return []
    })

    renderProposals()
    fireEvent.click(await screen.findByRole('checkbox', { name: /avslutade/i }))
    fireEvent.click(await screen.findByRole('button', { name: /omföreslå/i }))

    expect(await screen.findByRole('dialog')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /avbryt|stäng|avböj/i }))

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(window.open).not.toHaveBeenCalled()
  })
})

describe('Proposals Non-Ansluten guide (#22)', () => {
  const malmoMunicipality = {
    municipality_code: 1280,
    safe_name: 'malmo',
    proper_name: 'Malmö',
    in_system: false,
    path: null,
    lamnalank: null,
  }

  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('hemkommun', 'malmo')
    localStorage.setItem('hemkommunProper', 'Malmö')
    vi.mocked(api.apiMunicipalities).mockResolvedValue([malmoMunicipality])
    vi.mocked(api.apiProposals).mockResolvedValue([
      {
        id: 'should-not-show',
        municipality_safe_name: 'malmo',
        title: 'Ghost proposal',
        votes: 1,
        voting_active: true,
      },
    ])
  })

  it('shows a guide instead of a mirrored Förslag list', async () => {
    renderProposals('/forslag/malmo')

    expect(
      await screen.findByText(/ännu inte ansluten|inte ansluten till mitt förslag/i),
    ).toBeInTheDocument()
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
    expect(screen.queryByText('Ghost proposal')).not.toBeInTheDocument()
    expect(screen.queryByText(/inga aktiva förslag just nu/i)).not.toBeInTheDocument()
    expect(screen.queryByRole('checkbox', { name: /avslutade/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /lämna ett förslag/i })).not.toBeInTheDocument()
  })
})

describe('Proposals Rösta via Röstlänk (#20)', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('hemkommun', 'falun')
    localStorage.setItem('hemkommunProper', 'Falun')
    vi.mocked(api.apiMunicipalities).mockResolvedValue([falunMunicipality])
    vi.stubGlobal(
      'open',
      vi.fn(() => null),
    )
  })

  it('opens Röstlänk when present on an Aktivt förslag', async () => {
    vi.mocked(api.apiProposals).mockResolvedValue([
      {
        ...mockProposal,
        rostlank: 'https://sjalvservice.falun.se/forslag/show/m1',
      },
    ])

    renderProposals()

    fireEvent.click(await screen.findByRole('button', { name: /^rösta\b/i }))

    await waitFor(() => {
      expect(vi.mocked(window.open).mock.calls[0]?.[0]).toBe(
        'https://sjalvservice.falun.se/forslag/show/m1',
      )
    })
  })

  it('uses a soft fallback when Röstlänk is missing (no broken URL)', async () => {
    vi.mocked(api.apiProposals).mockResolvedValue([
      {
        ...mockProposal,
        rostlank: null,
      },
    ])

    renderProposals()

    const softCta = await screen.findByRole('button', { name: /^rösta\b/i })
    expect(softCta).toBeDisabled()
    expect(screen.queryByRole('link', { name: /^rösta\b/i })).not.toBeInTheDocument()
    expect(window.open).not.toHaveBeenCalled()
  })
})
