import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import { AVSLUTADE_MAPPING_TARGETS } from '../lib/adminApi'
import FancyCatOps from './FancyCatOps'

vi.mock('../lib/adminApi', () => ({
  // The page branches on the refusal status, so the double has to be the real
  // shape of the error rather than a plain Error.
  AdminApiError: class AdminApiError extends Error {
    status: number
    constructor(message: string, status: number) {
      super(message)
      this.name = 'AdminApiError'
      this.status = status
    }
  },
  getAdminSecret: vi.fn(),
  setAdminSecret: vi.fn(),
  apiAdminMunicipalities: vi.fn(),
  apiAdminStageKommun: vi.fn(),
  apiAdminConfirmKommun: vi.fn(),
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

/** No staging open — most of the 290 kommuner, and every settled Ansluten one. */
const NO_STAGING = {
  staged_at: null,
  staged_synced_at: null,
  staging_age_hours: null,
  staging_expires_at: null,
  staged_prior_in_system: null,
}

const STAGED_AT = '2026-09-08T09:00:00+00:00'
const EXPIRES_AT = '2026-09-22T09:00:00+00:00'
/** Rendered the way the page renders it, so the assertion survives a timezone. */
const EXPIRY_TEXT = new Date(EXPIRES_AT).toLocaleDateString('sv-SE')

const FALUN = {
  municipality_code: 2080,
  safe_name: 'falun-2080',
  proper_name: 'Falun',
  in_system: true,
  base_url: 'https://sjalvservice.falun.se/forslag/',
  active_url: 'https://sjalvservice.falun.se/forslag/activedata/99',
  archived_url: 'https://sjalvservice.falun.se/forslag/archiveddata/99',
  ...NO_STAGING,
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
  ...NO_STAGING,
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

/** Malmö mid-staging: mirrored, not Ansluten, confirmable. */
const MALMO_STAGED = {
  ...MALMO,
  base_url: 'https://sjalvservice.malmo.se/forslag/',
  active_url: 'https://sjalvservice.malmo.se/forslag/activedata/42',
  archived_url: 'https://sjalvservice.malmo.se/forslag/archiveddata/42',
  staged_at: STAGED_AT,
  staged_synced_at: STAGED_AT,
  staging_age_hours: 27,
  staging_expires_at: EXPIRES_AT,
  staged_prior_in_system: false,
}

/** Staged, but no sync finished behind it — confirm would 409 (ADR 0006). */
const MALMO_STAGED_SYNC_FAILED = { ...MALMO_STAGED, staged_synced_at: null }

const CLEAR_ESTIMATE = {
  troskel: 40,
  confidence: 1,
  agreed: 4,
  considered: 4,
  likely_changed: false,
}

const WEAK_ESTIMATE = {
  troskel: 140,
  confidence: 0.88,
  agreed: 44,
  considered: 50,
  likely_changed: true,
}

function stageResult(overrides: Record<string, unknown> = {}) {
  return {
    ...MALMO_STAGED,
    troskel_estimate: CLEAR_ESTIMATE,
    troskel_estimate_reason: null,
    ...overrides,
  }
}

function renderOps() {
  return render(
    <ThemeProvider>
      <FancyCatOps />
    </ThemeProvider>,
  )
}

/** A row of the kommun list — not an option of the connect form's select. */
function kommunRow(properName: string) {
  const row = screen
    .getAllByRole('listitem')
    .find((item) => item.textContent?.includes(properName))
  expect(row).toBeDefined()
  return row!
}

describe('FancyCatOps gate', () => {
  beforeEach(() => {
    vi.mocked(adminApi.getAdminSecret).mockReturnValue(null)
    vi.mocked(adminApi.setAdminSecret).mockReset()
    vi.mocked(adminApi.apiAdminMunicipalities).mockReset()
    vi.mocked(adminApi.apiAdminStageKommun).mockReset()
    vi.mocked(adminApi.apiAdminConfirmKommun).mockReset()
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

describe('FancyCatOps staging', () => {
  beforeEach(() => {
    vi.mocked(adminApi.getAdminSecret).mockReturnValue('ops-secret')
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([FALUN, MALMO])
    vi.mocked(adminApi.apiAdminStageKommun).mockReset()
    vi.mocked(adminApi.apiAdminConfirmKommun).mockReset()
  })

  async function stageMalmo() {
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
    fireEvent.click(screen.getByRole('button', { name: /spara och synka/i }))
  }

  it('shows a guiding example, the two steps, and standard-provider inputs', async () => {
    renderOps()

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /anslut kommun/i })).toBeInTheDocument()
    })
    expect(screen.getByText(/gävle/i)).toBeInTheDocument()
    expect(screen.getByText(/i två steg/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/base_url/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/service-id/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/aktiv feed-sökväg/i)).toHaveValue('activedata')
    expect(screen.getByLabelText(/arkiverad feed-sökväg/i)).toHaveValue('archiveddata')
  })

  it('offers no Tröskel field while staging: the number belongs to confirm', async () => {
    renderOps()

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /anslut kommun/i })).toBeInTheDocument()
    })
    expect(screen.queryByLabelText(/tröskel/i)).not.toBeInTheDocument()
    expect(screen.queryByLabelText(/manuellt verifierad/i)).not.toBeInTheDocument()
  })

  it('stages without sending a Tröskel, and keeps the feed paths it was given', async () => {
    vi.mocked(adminApi.apiAdminStageKommun).mockResolvedValue(stageResult())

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
    fireEvent.change(screen.getByLabelText(/service-id/i), { target: { value: '42' } })
    fireEvent.change(screen.getByLabelText(/aktiv feed-sökväg/i), {
      target: { value: 'feeds/activeproposaldata' },
    })
    fireEvent.change(screen.getByLabelText(/arkiverad feed-sökväg/i), {
      target: { value: 'feeds/archivedproposaldata' },
    })
    fireEvent.click(screen.getByRole('button', { name: /spara och synka/i }))

    await waitFor(() => {
      expect(adminApi.apiAdminStageKommun).toHaveBeenCalledWith('malmo-1280', {
        base_url: 'https://sjalvservice.malmo.se/forslag/',
        service_id: '42',
        active_feed_path: 'feeds/activeproposaldata',
        archived_feed_path: 'feeds/archivedproposaldata',
      })
    })
  })

  it('shows the estimate with the share of Förslag it agrees with', async () => {
    vi.mocked(adminApi.apiAdminStageKommun).mockResolvedValue(stageResult())

    await stageMalmo()

    await waitFor(() => {
      expect(screen.getByText(/mitt förslags estimat/i)).toBeInTheDocument()
    })
    const estimate = screen.getByText(/mitt förslags estimat/i)
    expect(estimate).toHaveTextContent('40 röster')
    expect(estimate).toHaveTextContent('4 av 4 Förslag (100 %)')
    expect(screen.getByText(/är staged/i)).toBeInTheDocument()
    expect(screen.queryByText(/ändrat sin tröskel/i)).not.toBeInTheDocument()
  })

  it('says a weak estimate means the Kommun probably changed its Tröskel', async () => {
    vi.mocked(adminApi.apiAdminStageKommun).mockResolvedValue(
      stageResult({ troskel_estimate: WEAK_ESTIMATE }),
    )

    await stageMalmo()

    await waitFor(() => {
      expect(screen.getByText(/ändrat sin tröskel/i)).toBeInTheDocument()
    })
    expect(screen.getByText(/mitt förslags estimat/i)).toHaveTextContent(
      '44 av 50 Förslag (88 %)',
    )
    // Not "the estimate is unreliable" — ADR 0010 is explicit about the
    // difference.
    expect(screen.queryByText(/opålitlig|otillförlitlig/i)).not.toBeInTheDocument()
  })

  it('explains a missing estimate from no history, and still offers confirm', async () => {
    vi.mocked(adminApi.apiAdminStageKommun).mockResolvedValue(
      stageResult({ troskel_estimate: null, troskel_estimate_reason: 'no_history' }),
    )

    await stageMalmo()

    await waitFor(() => {
      expect(screen.getByText(/inga förslag med avgjort utfall/i)).toBeInTheDocument()
    })
    expect(screen.getByLabelText(/tröskel \(antal röster\)/i)).toHaveValue('')
    expect(screen.getByRole('button', { name: /bekräfta och anslut/i })).toBeInTheDocument()
  })

  it('explains a missing estimate from no candidate, and still offers confirm', async () => {
    vi.mocked(adminApi.apiAdminStageKommun).mockResolvedValue(
      stageResult({ troskel_estimate: null, troskel_estimate_reason: 'no_candidate' }),
    )

    await stageMalmo()

    await waitFor(() => {
      expect(screen.getByText(/inget rimligt tröskelvärde/i)).toBeInTheDocument()
    })
    expect(screen.getByLabelText(/tröskel \(antal röster\)/i)).toHaveValue('')
    expect(screen.getByRole('button', { name: /bekräfta och anslut/i })).toBeInTheDocument()
  })

  it('offers no confirm at all when the sync failed', async () => {
    vi.mocked(adminApi.apiAdminStageKommun).mockResolvedValue(
      stageResult({
        ...MALMO_STAGED_SYNC_FAILED,
        sync_error: 'feed unreachable',
        troskel_estimate: null,
        troskel_estimate_reason: 'sync_failed',
      }),
    )

    await stageMalmo()

    await waitFor(() => {
      expect(screen.getByText(/feed unreachable/i)).toBeInTheDocument()
    })
    expect(screen.getByText(/URL:erna är sparade/i)).toBeInTheDocument()
    expect(screen.queryByLabelText(/tröskel \(antal röster\)/i)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /bekräfta/i })).not.toBeInTheDocument()
    // The list row says the same thing, and offers nothing that would 409.
    expect(kommunRow('Malmö')).toHaveTextContent(/senaste synken misslyckades/i)
  })

  it('pre-fills confirm with the estimate, and confirms the accepted number', async () => {
    vi.mocked(adminApi.apiAdminStageKommun).mockResolvedValue(stageResult())
    vi.mocked(adminApi.apiAdminConfirmKommun).mockResolvedValue({
      ...MALMO,
      in_system: true,
      voting_threshold: 40,
      voting_threshold_manually_verified: true,
    })

    await stageMalmo()

    await waitFor(() => {
      expect(screen.getByLabelText(/tröskel \(antal röster\)/i)).toHaveValue('40')
    })
    expect(screen.getByText(/förifyllt med vårt estimat/i)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /bekräfta och anslut/i }))

    await waitFor(() => {
      expect(adminApi.apiAdminConfirmKommun).toHaveBeenCalledWith('malmo-1280', 40)
    })
    await waitFor(() => {
      expect(kommunRow('Malmö')).toHaveTextContent('Ansluten')
    })
  })

  it('confirms the operator’s override rather than the estimate', async () => {
    vi.mocked(adminApi.apiAdminStageKommun).mockResolvedValue(stageResult())
    vi.mocked(adminApi.apiAdminConfirmKommun).mockResolvedValue({
      ...MALMO,
      in_system: true,
      voting_threshold: 200,
      voting_threshold_manually_verified: true,
    })

    await stageMalmo()

    const field = await screen.findByLabelText(/tröskel \(antal röster\)/i)
    fireEvent.change(field, { target: { value: '200' } })
    fireEvent.click(screen.getByRole('button', { name: /bekräfta och anslut/i }))

    await waitFor(() => {
      expect(adminApi.apiAdminConfirmKommun).toHaveBeenCalledWith('malmo-1280', 200)
    })
  })

  it('refuses to confirm without a Tröskel, and sends nothing', async () => {
    vi.mocked(adminApi.apiAdminStageKommun).mockResolvedValue(
      stageResult({ troskel_estimate: null, troskel_estimate_reason: 'no_history' }),
    )

    await stageMalmo()

    const button = await screen.findByRole('button', { name: /bekräfta och anslut/i })
    fireEvent.click(button)

    await waitFor(() => {
      expect(screen.getByText(/ange en tröskel/i)).toBeInTheDocument()
    })
    expect(adminApi.apiAdminConfirmKommun).not.toHaveBeenCalled()
  })

  it('refuses a Tröskel that is not a whole number of votes', async () => {
    vi.mocked(adminApi.apiAdminStageKommun).mockResolvedValue(stageResult())

    await stageMalmo()

    const field = await screen.findByLabelText(/tröskel \(antal röster\)/i)
    fireEvent.change(field, { target: { value: '0' } })
    fireEvent.click(screen.getByRole('button', { name: /bekräfta och anslut/i }))

    await waitFor(() => {
      expect(screen.getByText(/helt antal röster över noll/i)).toBeInTheDocument()
    })
    expect(adminApi.apiAdminConfirmKommun).not.toHaveBeenCalled()
  })
})

describe('FancyCatOps confirming from the kommun list', () => {
  beforeEach(() => {
    vi.mocked(adminApi.getAdminSecret).mockReturnValue('ops-secret')
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([FALUN, MALMO_STAGED])
    vi.mocked(adminApi.apiAdminStageKommun).mockReset()
    vi.mocked(adminApi.apiAdminConfirmKommun).mockReset()
  })

  it('shows a staged kommun with its age and expiry', async () => {
    renderOps()

    await waitFor(() => {
      expect(kommunRow('Malmö')).toHaveTextContent(/staged sedan 27 timmar/i)
    })
    expect(kommunRow('Malmö')).toHaveTextContent(`upphör ${EXPIRY_TEXT}`)
    expect(kommunRow('Malmö')).not.toHaveTextContent('Ej ansluten')
  })

  it('confirms a staging from the list, in a session that never staged it', async () => {
    vi.mocked(adminApi.apiAdminConfirmKommun).mockResolvedValue({
      ...MALMO_STAGED,
      ...NO_STAGING,
      in_system: true,
      voting_threshold: 140,
      voting_threshold_manually_verified: true,
    })

    renderOps()

    const row = await waitFor(() => kommunRow('Malmö'))
    fireEvent.click(within(row).getByRole('button', { name: /bekräfta tröskel/i }))

    // Nothing to pre-fill: the estimate lived in the staging response, which
    // this session never saw.
    const field = within(kommunRow('Malmö')).getByLabelText(/tröskel \(antal röster\)/i)
    expect(field).toHaveValue('')
    expect(
      within(kommunRow('Malmö')).getByText(/räknas fram när kommunen stagas/i),
    ).toBeInTheDocument()

    fireEvent.change(field, { target: { value: '140' } })
    fireEvent.click(
      within(kommunRow('Malmö')).getByRole('button', { name: /bekräfta och anslut/i }),
    )

    await waitFor(() => {
      expect(adminApi.apiAdminConfirmKommun).toHaveBeenCalledWith('malmo-1280', 140)
    })
    await waitFor(() => {
      expect(kommunRow('Malmö')).toHaveTextContent('Ansluten')
    })
    expect(kommunRow('Malmö')).not.toHaveTextContent(/staged sedan/i)
  })

  it('offers no confirm on a staging whose sync never finished', async () => {
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([
      FALUN,
      MALMO_STAGED_SYNC_FAILED,
    ])

    renderOps()

    const row = await waitFor(() => kommunRow('Malmö'))
    expect(row).toHaveTextContent(/staged sedan 27 timmar/i)
    expect(row).toHaveTextContent(/senaste synken misslyckades/i)
    expect(within(row).queryByRole('button', { name: /bekräfta/i })).not.toBeInTheDocument()
  })

  it('presents an expired staging as a state, not as raw error text', async () => {
    const { AdminApiError } = adminApi
    vi.mocked(adminApi.apiAdminConfirmKommun).mockRejectedValue(
      new AdminApiError(
        'Staging expired and its Förslag were discarded; stage the Kommun again',
        409,
      ),
    )

    renderOps()

    const row = await waitFor(() => kommunRow('Malmö'))
    fireEvent.click(within(row).getByRole('button', { name: /bekräfta tröskel/i }))
    const field = within(kommunRow('Malmö')).getByLabelText(/tröskel \(antal röster\)/i)
    fireEvent.change(field, { target: { value: '140' } })
    fireEvent.click(
      within(kommunRow('Malmö')).getByRole('button', { name: /bekräfta och anslut/i }),
    )

    await waitFor(() => {
      expect(screen.getByText(/går inte längre att bekräfta/i)).toBeInTheDocument()
    })
    // The server's account of what it did with the staging is kept.
    expect(screen.getByText(/går inte längre att bekräfta/i)).toHaveTextContent(
      /discarded/i,
    )
  })

  it('pre-fills a previously confirmed Tröskel when an Ansluten kommun is restaged', async () => {
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([
      {
        ...MALMO_STAGED,
        in_system: true,
        staged_prior_in_system: true,
        voting_threshold: 90,
        voting_threshold_manually_verified: true,
      },
    ])

    renderOps()

    const row = await waitFor(() => kommunRow('Malmö'))
    fireEvent.click(within(row).getByRole('button', { name: /bekräfta tröskel/i }))

    expect(
      within(kommunRow('Malmö')).getByLabelText(/tröskel \(antal röster\)/i),
    ).toHaveValue('90')
    expect(
      within(kommunRow('Malmö')).getByText(/tidigare bekräftade tröskel/i),
    ).toBeInTheDocument()
  })

  it('never pre-fills a Tröskel nobody confirmed', async () => {
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([
      { ...MALMO_STAGED, voting_threshold: 75, voting_threshold_manually_verified: false },
    ])

    renderOps()

    const row = await waitFor(() => kommunRow('Malmö'))
    fireEvent.click(within(row).getByRole('button', { name: /bekräfta tröskel/i }))

    expect(
      within(kommunRow('Malmö')).getByLabelText(/tröskel \(antal röster\)/i),
    ).toHaveValue('')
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
        },
        {
          raw_decision: 'Beslutad',
          standardized_decision: 'Beslut fattat',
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
          },
          {
            raw_decision: 'Beslutad',
            standardized_decision: 'Beslut fattat',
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
