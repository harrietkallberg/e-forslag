import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { MunicipalityProvider } from '../contexts/MunicipalityContext'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import * as api from '../lib/api'
import { HemkommunSwitcher } from './HemkommunSwitcher'

vi.mock('../lib/api', () => ({
  apiProposals: vi.fn(),
  apiMunicipalities: vi.fn(),
  apiRecordEfterfragan: vi.fn(),
}))

function renderSwitcher() {
  return render(
    <ThemeProvider>
      <MunicipalityProvider>
        <MemoryRouter initialEntries={['/forslag/falun']}>
          <Routes>
            <Route
              path="/forslag/:municipality_safe_name"
              element={
                <div>
                  <HemkommunSwitcher />
                  <div data-testid="kommunsida">Kommunsida</div>
                </div>
              }
            />
          </Routes>
        </MemoryRouter>
      </MunicipalityProvider>
    </ThemeProvider>,
  )
}

describe('HemkommunSwitcher', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('hemkommun', 'falun')
    localStorage.setItem('hemkommunProper', 'Falun')
    vi.mocked(api.apiMunicipalities).mockResolvedValue([
      {
        municipality_code: 2080,
        safe_name: 'falun',
        proper_name: 'Falun',
        in_system: true,
        path: null,
      },
      {
        municipality_code: 2180,
        safe_name: 'gavle',
        proper_name: 'Gävle',
        in_system: true,
        path: null,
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

  it('changes Hemkommun and opens that Kommunsida', async () => {
    renderSwitcher()

    fireEvent.click(screen.getByRole('button', { name: /byt hemkommun \(falun\)/i }))
    const input = await screen.findByPlaceholderText(/sök kommun/i)
    fireEvent.change(input, { target: { value: 'Gäv' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Gävle' }))

    await waitFor(() => {
      expect(localStorage.getItem('hemkommun')).toBe('gavle')
    })
    expect(localStorage.getItem('hemkommunProper')).toBe('Gävle')
    expect(screen.getByTestId('kommunsida')).toBeInTheDocument()
    expect(api.apiRecordEfterfragan).not.toHaveBeenCalled()
  })

  it('records Efterfrågan when switching to a non-Ansluten Hemkommun', async () => {
    renderSwitcher()

    fireEvent.click(screen.getByRole('button', { name: /byt hemkommun \(falun\)/i }))
    const input = await screen.findByPlaceholderText(/sök kommun/i)
    fireEvent.change(input, { target: { value: 'Malmö' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Malmö' }))

    await waitFor(() => {
      expect(api.apiRecordEfterfragan).toHaveBeenCalledWith(
        expect.objectContaining({ municipality_safe_name: 'malmo' }),
      )
    })
    expect(localStorage.getItem('hemkommun')).toBe('malmo')
  })

  it('opens Hela Sverige without writing Hemkommun', async () => {
    render(
      <ThemeProvider>
        <MunicipalityProvider>
          <MemoryRouter initialEntries={['/forslag/falun']}>
            <Routes>
              <Route
                path="/forslag/:municipality_safe_name"
                element={<HemkommunSwitcher />}
              />
              <Route path="/utforska" element={<div data-testid="explore">Hela Sverige</div>} />
            </Routes>
          </MemoryRouter>
        </MunicipalityProvider>
      </ThemeProvider>,
    )

    fireEvent.click(screen.getByRole('link', { name: /hela sverige/i }))

    expect(await screen.findByTestId('explore')).toBeInTheDocument()
    expect(localStorage.getItem('hemkommun')).toBe('falun')
  })
})
