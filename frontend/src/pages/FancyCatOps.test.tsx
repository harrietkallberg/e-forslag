import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import FancyCatOps from './FancyCatOps'

vi.mock('../lib/adminApi', () => ({
  getAdminSecret: vi.fn(),
  setAdminSecret: vi.fn(),
  apiAdminMunicipalities: vi.fn(),
  apiAdminConnectKommun: vi.fn(),
  extractServiceId: vi.fn((kommun: { active_url?: string | null }) => {
    const feed = kommun.active_url || ''
    const match = feed.match(/\/(?:activedata|archiveddata)\/(\d+)/)
    return match?.[1] ?? ''
  }),
  isConnectFormKommun: vi.fn(
    (kommun: { safe_name: string }) => kommun.safe_name !== 'goteborg-1480',
  ),
}))

import * as adminApi from '../lib/adminApi'

const FALUN = {
  municipality_code: 2080,
  safe_name: 'falun-2080',
  proper_name: 'Falun',
  in_system: true,
  base_url: 'https://sjalvservice.falun.se/forslag/',
  active_url: 'https://sjalvservice.falun.se/forslag/activedata/99',
  archived_url: 'https://sjalvservice.falun.se/forslag/archiveddata/99',
  voting_threshold: 40,
  voting_threshold_manually_verified: false,
}

const MALMO = {
  municipality_code: 1280,
  safe_name: 'malmo-1280',
  proper_name: 'Malmö',
  in_system: false,
  base_url: null,
  active_url: null,
  archived_url: null,
  voting_threshold: null,
  voting_threshold_manually_verified: false,
}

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
    vi.mocked(adminApi.apiAdminConnectKommun).mockReset()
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
      return [FALUN]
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
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([FALUN])

    renderOps()

    await waitFor(() => {
      expect(screen.getByRole('listitem')).toHaveTextContent('Falun')
    })
    expect(screen.queryByLabelText(/hemlighet|secret/i)).not.toBeInTheDocument()
  })
})

describe('FancyCatOps connect', () => {
  beforeEach(() => {
    vi.mocked(adminApi.getAdminSecret).mockReturnValue('ops-secret')
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([FALUN, MALMO])
  })

  it('shows a guiding example and standard-provider inputs after unlock', async () => {
    renderOps()

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /anslut kommun/i })).toBeInTheDocument()
    })
    expect(screen.getByText(/gävle/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/base_url/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/service-id/i)).toBeInTheDocument()
  })

  it('submits connect and shows sync errors without clearing staged URLs', async () => {
    vi.mocked(adminApi.apiAdminConnectKommun).mockResolvedValue({
      ...MALMO,
      base_url: 'https://sjalvservice.malmo.se/forslag/',
      active_url: 'https://sjalvservice.malmo.se/forslag/activedata/42',
      archived_url: 'https://sjalvservice.malmo.se/forslag/archiveddata/42',
      sync_error: 'feed unreachable',
    })

    renderOps()

    await waitFor(() => {
      expect(screen.getByLabelText(/kommun/i)).toBeInTheDocument()
    })

    fireEvent.change(screen.getByLabelText(/kommun/i), {
      target: { value: 'malmo-1280' },
    })
    fireEvent.change(screen.getByLabelText(/base_url/i), {
      target: { value: 'https://sjalvservice.malmo.se/forslag/' },
    })
    fireEvent.change(screen.getByLabelText(/service-id/i), {
      target: { value: '42' },
    })
    fireEvent.click(screen.getByRole('button', { name: /spara och synka/i }))

    await waitFor(() => {
      expect(screen.getByText(/feed unreachable/i)).toBeInTheDocument()
    })
    expect(adminApi.apiAdminConnectKommun).toHaveBeenCalledWith(
      'malmo-1280',
      expect.objectContaining({
        base_url: 'https://sjalvservice.malmo.se/forslag/',
        service_id: '42',
      }),
    )
  })
})
