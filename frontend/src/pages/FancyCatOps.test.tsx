import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import FancyCatOps from './FancyCatOps'

vi.mock('../lib/adminApi', () => ({
  getAdminSecret: vi.fn(),
  setAdminSecret: vi.fn(),
  apiAdminMunicipalities: vi.fn(),
}))

import * as adminApi from '../lib/adminApi'

function renderOps() {
  return render(
    <ThemeProvider>
      <FancyCatOps />
    </ThemeProvider>,
  )
}

describe('FancyCatOps gate', () => {
  beforeEach(() => {
    vi.mocked(adminApi.getAdminSecret).mockReturnValue(null)
    vi.mocked(adminApi.setAdminSecret).mockReset()
    vi.mocked(adminApi.apiAdminMunicipalities).mockReset()
  })

  it('does not show kommuner before the operator pastes the secret', () => {
    renderOps()

    expect(screen.getByLabelText(/hemlighet|secret/i)).toBeInTheDocument()
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
    expect(screen.queryByText(/falun/i)).not.toBeInTheDocument()
  })

  it('lists kommuner after the operator pastes the secret', async () => {
    vi.mocked(adminApi.apiAdminMunicipalities).mockImplementation(async () => {
      vi.mocked(adminApi.getAdminSecret).mockReturnValue('ops-secret')
      return [
        {
          municipality_code: 2080,
          safe_name: 'falun-2080',
          proper_name: 'Falun',
          in_system: true,
          base_url: 'https://sjalvservice.falun.se/forslag/',
          active_url: 'https://sjalvservice.falun.se/forslag/activedata/99',
          archived_url: 'https://sjalvservice.falun.se/forslag/archiveddata/99',
        },
      ]
    })

    renderOps()
    fireEvent.change(screen.getByLabelText(/hemlighet|secret/i), {
      target: { value: 'ops-secret' },
    })
    fireEvent.click(screen.getByRole('button', { name: /lås upp/i }))

    await waitFor(() => {
      expect(screen.getByRole('listitem')).toHaveTextContent('Falun')
    })
    expect(adminApi.setAdminSecret).toHaveBeenCalledWith('ops-secret')
    expect(screen.getByRole('listitem')).toHaveTextContent('Ansluten')
    expect(screen.queryByLabelText(/hemlighet|secret/i)).not.toBeInTheDocument()
  })

  it('shows an error and no kommuner when the secret is rejected', async () => {
    vi.mocked(adminApi.apiAdminMunicipalities).mockRejectedValue(
      new Error('Unauthorized'),
    )

    renderOps()
    fireEvent.change(screen.getByLabelText(/hemlighet|secret/i), {
      target: { value: 'wrong-secret' },
    })
    fireEvent.click(screen.getByRole('button', { name: /lås upp/i }))

    await waitFor(() => {
      expect(screen.getByText(/unauthorized/i)).toBeInTheDocument()
    })
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
    expect(screen.getByLabelText(/hemlighet|secret/i)).toBeInTheDocument()
    expect(adminApi.setAdminSecret).not.toHaveBeenCalled()
  })

  it('lists kommuner when a secret is already in sessionStorage', async () => {
    vi.mocked(adminApi.getAdminSecret).mockReturnValue('ops-secret')
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([
      {
        municipality_code: 2080,
        safe_name: 'falun-2080',
        proper_name: 'Falun',
        in_system: true,
        base_url: 'https://sjalvservice.falun.se/forslag/',
        active_url: 'https://sjalvservice.falun.se/forslag/activedata/99',
        archived_url: 'https://sjalvservice.falun.se/forslag/archiveddata/99',
      },
    ])

    renderOps()

    await waitFor(() => {
      expect(screen.getByRole('listitem')).toHaveTextContent('Falun')
    })
    expect(screen.queryByLabelText(/hemlighet|secret/i)).not.toBeInTheDocument()
  })
})
