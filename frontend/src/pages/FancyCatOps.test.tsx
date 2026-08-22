import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import { AVSLUTADE_MAPPING_TARGETS } from '../lib/adminApi'
import FancyCatOps from './FancyCatOps'

vi.mock('../lib/adminApi', () => ({
  getAdminSecret: vi.fn(),
  setAdminSecret: vi.fn(),
  apiAdminMunicipalities: vi.fn(),
  apiAdminConnectKommun: vi.fn(),
  apiAdminDecisionWorkspace: vi.fn(),
  apiAdminUpsertDecisionMapping: vi.fn(),
  extractServiceId: vi.fn((kommun: { active_url?: string | null }) => {
    const feed = kommun.active_url || ''
    return feed.split('/').filter(Boolean).at(-1) ?? ''
  }),
  extractFeedPath: vi.fn((feed: string | null, _base: string | null, fallback: string) => {
    if (!feed) return fallback
    const parts = feed.split('/').filter(Boolean)
    return parts.at(-2) ?? fallback
  }),
  isConnectFormKommun: vi.fn(
    (kommun: { safe_name: string }) => kommun.safe_name !== 'goteborg-1480',
  ),
  AVSLUTADE_MAPPING_TARGETS: [
    'Avvisat utan publicering',
    'Utreds ej, för få röster',
    'Ej längre listad',
    'Genomförs ej',
    'Utredning pågår',
    'Beslut fattat',
    'Genomförs',
  ],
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
  has_unmapped_decisions: true,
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
  has_unmapped_decisions: false,
}

const MALMO_ANSLUTEN = {
  ...MALMO,
  in_system: true,
  base_url: 'https://malmo.se/forslag/',
  active_url: 'https://malmo.se/forslag/activedata/99',
  archived_url: 'https://malmo.se/forslag/archiveddata/99',
  has_unmapped_decisions: true,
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
    vi.mocked(adminApi.apiAdminDecisionWorkspace).mockReset()
    vi.mocked(adminApi.apiAdminUpsertDecisionMapping).mockReset()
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
    expect(screen.getByRole('button', { name: /falun/i })).toHaveTextContent(/omappade/i)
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
    expect(screen.getByLabelText(/aktiv feed-sökväg/i)).toHaveValue('activedata')
    expect(screen.getByLabelText(/arkiverad feed-sökväg/i)).toHaveValue('archiveddata')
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
      expect(screen.getByLabelText(/^kommun$/i)).toBeInTheDocument()
    })

    fireEvent.change(screen.getByLabelText(/^kommun$/i), {
      target: { value: 'malmo-1280' },
    })
    fireEvent.change(screen.getByLabelText(/base_url/i), {
      target: { value: 'https://sjalvservice.malmo.se/forslag/' },
    })
    fireEvent.change(screen.getByLabelText(/service-id/i), {
      target: { value: '42' },
    })
    fireEvent.change(screen.getByLabelText(/aktiv feed-sökväg/i), {
      target: { value: 'feeds/activeproposaldata' },
    })
    fireEvent.change(screen.getByLabelText(/arkiverad feed-sökväg/i), {
      target: { value: 'feeds/archivedproposaldata' },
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
        active_feed_path: 'feeds/activeproposaldata',
        archived_feed_path: 'feeds/archivedproposaldata',
      }),
    )
  })
})

describe('FancyCatOps decision mapping workspace', () => {
  beforeEach(() => {
    vi.mocked(adminApi.getAdminSecret).mockReturnValue('ops-secret')
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([FALUN])
    vi.mocked(adminApi.apiAdminDecisionWorkspace).mockResolvedValue({
      mappings: [
        {
          raw_decision: 'Avslag',
          standardized_decision: 'Genomförs ej',
          progress_num: 4,
        },
      ],
      unmapped: ['Beslutad'],
    })
    vi.mocked(adminApi.apiAdminUpsertDecisionMapping).mockReset()
  })

  it('shows existing mappings and unmapped labels after picking a Kommun', async () => {
    renderOps()

    fireEvent.click(await screen.findByRole('button', { name: /falun/i }))

    await waitFor(() => {
      expect(screen.getByText(/beslutsmappning/i)).toBeInTheDocument()
    })
    expect(screen.getByText('Avslag')).toBeInTheDocument()
    expect(screen.getByText('Beslutad')).toBeInTheDocument()
    expect(screen.queryByLabelText(/progress_num/i)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /ta bort/i })).not.toBeInTheDocument()
  })

  it('offers only the seven Avslutade Status values as mapping targets', async () => {
    renderOps()
    fireEvent.click(await screen.findByRole('button', { name: /falun/i }))

    const unmappedSelect = await screen.findByLabelText('Beslutad')
    const options = within(unmappedSelect).getAllByRole('option')
    expect(options.map((option) => option.textContent)).toEqual([
      'Välj Status…',
      ...AVSLUTADE_MAPPING_TARGETS,
    ])
    expect(options.map((option) => option.textContent)).not.toContain('Röstning pågår')
    expect(options.map((option) => option.textContent)).not.toContain('Avslag')
  })

  it('saves a mapping for an unmapped label', async () => {
    vi.mocked(adminApi.apiAdminUpsertDecisionMapping).mockResolvedValue({
      mappings: [
        {
          raw_decision: 'Avslag',
          standardized_decision: 'Genomförs ej',
          progress_num: 4,
        },
        {
          raw_decision: 'Beslutad',
          standardized_decision: 'Beslut fattat',
          progress_num: null,
        },
      ],
      unmapped: [],
    })

    renderOps()
    fireEvent.click(await screen.findByRole('button', { name: /falun/i }))

    const select = await screen.findByLabelText('Beslutad')
    fireEvent.change(select, { target: { value: 'Beslut fattat' } })
    const unmappedRow = select.closest('li')
    expect(unmappedRow).not.toBeNull()
    fireEvent.click(within(unmappedRow!).getByRole('button', { name: /^spara$/i }))

    await waitFor(() => {
      expect(adminApi.apiAdminUpsertDecisionMapping).toHaveBeenCalledWith(
        'falun-2080',
        'Beslutad',
        'Beslut fattat',
      )
    })
    expect(screen.queryByRole('heading', { name: /omappade råetiketter/i })).not.toBeInTheDocument()
  })

  it('does not show a late workspace under a later-selected Kommun', async () => {
    let resolveFalun: (workspace: {
      mappings: Array<{
        raw_decision: string
        standardized_decision: string
        progress_num: number | null
      }>
      unmapped: string[]
    }) => void = () => {}
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([FALUN, MALMO_ANSLUTEN])
    vi.mocked(adminApi.apiAdminDecisionWorkspace).mockImplementation(async (safeName) => {
      if (safeName === 'falun-2080') {
        return new Promise((resolve) => {
          resolveFalun = resolve
        })
      }
      return { mappings: [], unmapped: ['Malmö-etikett'] }
    })

    renderOps()
    fireEvent.click(await screen.findByRole('button', { name: /falun/i }))
    fireEvent.click(await screen.findByRole('button', { name: /malmö/i }))

    await waitFor(() => {
      expect(screen.getByText(/beslutsmappning — malmö/i)).toBeInTheDocument()
    })
    expect(screen.getByText('Malmö-etikett')).toBeInTheDocument()

    await act(async () => {
      resolveFalun({
        mappings: [
          {
            raw_decision: 'Avslag',
            standardized_decision: 'Genomförs ej',
            progress_num: 4,
          },
        ],
        unmapped: ['Beslutad'],
      })
    })

    expect(screen.getByText(/beslutsmappning — malmö/i)).toBeInTheDocument()
    expect(screen.getByText('Malmö-etikett')).toBeInTheDocument()
    expect(screen.queryByText('Avslag')).not.toBeInTheDocument()
    expect(screen.queryByText('Beslutad')).not.toBeInTheDocument()
  })

  it('does not apply a late save under a later-selected Kommun', async () => {
    let resolveSave: (workspace: {
      mappings: Array<{
        raw_decision: string
        standardized_decision: string
        progress_num: number | null
      }>
      unmapped: string[]
    }) => void = () => {}
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([FALUN, MALMO_ANSLUTEN])
    vi.mocked(adminApi.apiAdminDecisionWorkspace).mockImplementation(async (safeName) => {
      if (safeName === 'falun-2080') {
        return {
          mappings: [
            {
              raw_decision: 'Avslag',
              standardized_decision: 'Genomförs ej',
              progress_num: 4,
            },
          ],
          unmapped: ['Beslutad'],
        }
      }
      return { mappings: [], unmapped: ['Malmö-etikett'] }
    })
    vi.mocked(adminApi.apiAdminUpsertDecisionMapping).mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveSave = resolve
        }),
    )

    renderOps()
    fireEvent.click(await screen.findByRole('button', { name: /falun/i }))
    const select = await screen.findByLabelText('Beslutad')
    fireEvent.change(select, { target: { value: 'Beslut fattat' } })
    const unmappedRow = select.closest('li')
    expect(unmappedRow).not.toBeNull()
    fireEvent.click(within(unmappedRow!).getByRole('button', { name: /^spara$/i }))

    fireEvent.click(screen.getByRole('button', { name: /malmö/i }))
    await waitFor(() => {
      expect(screen.getByText(/beslutsmappning — malmö/i)).toBeInTheDocument()
    })
    expect(screen.getByText('Malmö-etikett')).toBeInTheDocument()

    await act(async () => {
      resolveSave({
        mappings: [
          {
            raw_decision: 'Avslag',
            standardized_decision: 'Genomförs ej',
            progress_num: 4,
          },
          {
            raw_decision: 'Beslutad',
            standardized_decision: 'Beslut fattat',
            progress_num: null,
          },
        ],
        unmapped: [],
      })
    })

    expect(screen.getByText(/beslutsmappning — malmö/i)).toBeInTheDocument()
    expect(screen.getByText('Malmö-etikett')).toBeInTheDocument()
    expect(screen.queryByText('Beslutad')).not.toBeInTheDocument()
  })
})
