import { render, screen, waitFor } from '@testing-library/react'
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
  municipality_safe_name: 'stockholm',
  matter_id: 'm1',
  title: 'Fler cykelbanor i innerstan',
  votes: 12,
  voting_active: true,
}

function renderProposals() {
  return render(
    <ThemeProvider>
      <MunicipalityProvider>
        <MemoryRouter initialEntries={['/forslag/stockholm']}>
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
    vi.mocked(api.apiProposals).mockResolvedValue([mockProposal])
    vi.mocked(api.apiMunicipalities).mockResolvedValue([
      {
        municipality_code: 180,
        safe_name: 'stockholm',
        proper_name: 'Stockholm',
        in_system: true,
        path: null,
      },
    ])
  })

  it('lists Aktiva förslag instead of presenting a swipe deck', async () => {
    renderProposals()

    await waitFor(() => {
      expect(screen.getByRole('list')).toBeInTheDocument()
    })
    expect(screen.getByRole('listitem')).toHaveTextContent('Fler cykelbanor i innerstan')
    expect(screen.queryByRole('button', { name: /ångra|undo/i })).not.toBeInTheDocument()
  })
})
