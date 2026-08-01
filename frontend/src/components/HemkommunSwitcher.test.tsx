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
}))

function renderSwitcher() {
  return render(
    <ThemeProvider>
      <MunicipalityProvider>
        <MemoryRouter initialEntries={['/forslag/stockholm']}>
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
    localStorage.setItem('hemkommun', 'stockholm')
    localStorage.setItem('hemkommunProper', 'Stockholm')
    vi.mocked(api.apiMunicipalities).mockResolvedValue([
      {
        municipality_code: 180,
        safe_name: 'stockholm',
        proper_name: 'Stockholm',
        in_system: true,
        path: null,
      },
      {
        municipality_code: 1480,
        safe_name: 'goteborg',
        proper_name: 'Göteborg',
        in_system: true,
        path: null,
      },
    ])
  })

  it('changes Hemkommun and opens that Kommunsida', async () => {
    renderSwitcher()

    fireEvent.click(screen.getByRole('button', { name: /byt hemkommun|stockholm/i }))
    const input = await screen.findByPlaceholderText(/sök kommun/i)
    fireEvent.change(input, { target: { value: 'Göte' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Göteborg' }))

    await waitFor(() => {
      expect(localStorage.getItem('hemkommun')).toBe('goteborg')
    })
    expect(localStorage.getItem('hemkommunProper')).toBe('Göteborg')
    expect(screen.getByTestId('kommunsida')).toBeInTheDocument()
  })
})
