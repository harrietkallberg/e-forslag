import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import FancyCatOps from './FancyCatOps'

/**
 * Only the requests are doubled.
 *
 * `AdminApiError`, `confirmRefusalReason` and the URL helpers are pure, and a
 * hand-written stand-in for them is a second implementation that can quietly
 * disagree with the real one — which is exactly how the page ended up
 * branching on something the module does not do. The page's reading of a
 * refusal is the thing under test here, so it has to be the real reading.
 */
vi.mock('../lib/adminApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../lib/adminApi')>()),
  getAdminSecret: vi.fn(),
  setAdminSecret: vi.fn(),
  apiAdminMunicipalities: vi.fn(),
  apiAdminStageKommun: vi.fn(),
  apiAdminConfirmKommun: vi.fn(),
  apiAdminDecisionWorkspace: vi.fn(),
  apiAdminPreviewDecisionDrafts: vi.fn(),
  apiAdminSaveDecisionDrafts: vi.fn(),
  // The Beslutsmappning subpage lists flagged labels as soon as it opens.
  apiAdminFlaggedDecisionMappings: vi.fn(async () => ({ flagged: [] })),
  // The annotation section loads a card as soon as the page is unlocked, so
  // every test that unlocks it gets an empty queue unless it says otherwise.
  apiAdminAmneAnnotationNext: vi.fn(async () => ({
    card: null,
    labels: [],
    progress: { labelled: 0, skipped: 0 },
  })),
  apiAdminAmneAnnotationAnswer: vi.fn(),
  apiAdminAmneAnnotationUndo: vi.fn(),
  apiAdminForslagstypAnnotationNext: vi.fn(async () => ({
    card: null,
    labels: [],
    progress: { labelled: 0, skipped: 0 },
  })),
  apiAdminForslagstypAnnotationAnswer: vi.fn(),
  apiAdminForslagstypAnnotationUndo: vi.fn(),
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
  unmapped_label_count: 2,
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
  unmapped_label_count: 0,
}

const MALMO_ANSLUTEN = {
  ...MALMO,
  in_system: true,
  base_url: 'https://malmo.se/forslag/',
  active_url: 'https://malmo.se/forslag/activedata/99',
  archived_url: 'https://malmo.se/forslag/archiveddata/99',
  unmapped_label_count: 1,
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

const ANSLUT_KOMMUN = '/fancy-cat-ops/anslut-kommun'
const ANNOTERING = '/fancy-cat-ops/annotering'
const BESLUTSMAPPNING = '/fancy-cat-ops/beslutsmappning'

/**
 * The ops page as the app mounts it, at one of its subpages. Plain
 * `/fancy-cat-ops` opens on Anslut kommun.
 */
function renderOps(path = '/fancy-cat-ops') {
  return render(
    <ThemeProvider>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/fancy-cat-ops/*" element={<FancyCatOps />} />
        </Routes>
      </MemoryRouter>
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
    // Unlocked: the three subpages are one click away.
    expect(screen.getByRole('navigation', { name: 'Ops' })).toBeInTheDocument()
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
    fireEvent.click(screen.getByRole('button', { name: /spara och staga/i }))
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
    fireEvent.click(screen.getByRole('button', { name: /spara och staga/i }))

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
    // What expiry would cost, which is not the same for every Kommun: this one
    // was never Ansluten, so its mirrored Förslag would go (ADR 0010).
    expect(kommunRow('Malmö')).toHaveTextContent(/förslagen tas då bort/i)
  })

  it('says a restaged Ansluten kommun would be put back, not emptied', async () => {
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([
      { ...MALMO_STAGED, in_system: true, staged_prior_in_system: true },
    ])

    renderOps()

    await waitFor(() => {
      expect(kommunRow('Malmö')).toHaveTextContent(/återgår då till ansluten/i)
    })
    expect(kommunRow('Malmö')).not.toHaveTextContent(/tas då bort/i)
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

  /** Bekräfta från raden, med den Tröskel operatören skriver in. */
  async function confirmFromList(troskel = '140') {
    renderOps()
    const row = await waitFor(() => kommunRow('Malmö'))
    fireEvent.click(within(row).getByRole('button', { name: /bekräfta tröskel/i }))
    const field = within(kommunRow('Malmö')).getByLabelText(/tröskel \(antal röster\)/i)
    fireEvent.change(field, { target: { value: troskel } })
    fireEvent.click(
      within(kommunRow('Malmö')).getByRole('button', { name: /bekräfta och anslut/i }),
    )
  }

  it('says a discarded staging deleted the Förslag, in Swedish', async () => {
    const { AdminApiError } = adminApi
    vi.mocked(adminApi.apiAdminConfirmKommun).mockRejectedValue(
      new AdminApiError(
        'Staging expired and its Förslag were discarded; stage the Kommun again',
        409,
        'expired_discarded',
      ),
    )
    // Expiry already happened server-side, so the next list is the truth.
    vi.mocked(adminApi.apiAdminMunicipalities)
      .mockResolvedValueOnce([FALUN, MALMO_STAGED])
      .mockResolvedValue([FALUN, MALMO])

    await confirmFromList()

    await waitFor(() => {
      expect(kommunRow('Malmö')).toHaveTextContent(/förslagen är borttagna/i)
    })
    expect(kommunRow('Malmö')).toHaveTextContent(/staga kommunen igen/i)
    // The refusal is a state, not the server's English.
    expect(screen.queryByText(/discarded/i)).not.toBeInTheDocument()
    // The row reloaded, so it stops offering a confirm that cannot succeed.
    expect(
      within(kommunRow('Malmö')).queryByRole('button', { name: /bekräfta tröskel/i }),
    ).not.toBeInTheDocument()
  })

  it('says a reverted staging kept them, which is the opposite outcome', async () => {
    const { AdminApiError } = adminApi
    vi.mocked(adminApi.apiAdminConfirmKommun).mockRejectedValue(
      new AdminApiError(
        'Staging expired; the Kommun is Ansluten again on its previous state',
        409,
        'expired_reverted',
      ),
    )
    vi.mocked(adminApi.apiAdminMunicipalities)
      .mockResolvedValueOnce([
        FALUN,
        { ...MALMO_STAGED, in_system: true, staged_prior_in_system: true },
      ])
      .mockResolvedValue([FALUN, { ...MALMO_ANSLUTEN, base_url: MALMO_STAGED.base_url }])

    await confirmFromList()

    await waitFor(() => {
      expect(kommunRow('Malmö')).toHaveTextContent(/har kvar sina förslag/i)
    })
    expect(kommunRow('Malmö')).toHaveTextContent(/ansluten igen/i)
    // Nothing was deleted here, and the row must not say it was.
    expect(kommunRow('Malmö')).not.toHaveTextContent(/borttagna/i)
  })

  it('tells a staging that is gone from one whose sync never landed', async () => {
    const { AdminApiError } = adminApi
    vi.mocked(adminApi.apiAdminConfirmKommun).mockRejectedValue(
      new AdminApiError('Kommun is not staged; stage it before confirming', 409, 'not_staged'),
    )

    await confirmFromList()

    await waitFor(() => {
      expect(kommunRow('Malmö')).toHaveTextContent(/inte staged längre/i)
    })
    expect(kommunRow('Malmö')).not.toHaveTextContent(/lyckad synk/i)
  })

  it('keeps a rejected Tröskel in the form rather than ending the staging', async () => {
    // Near-unreachable behind the form's own check, but a 400 that does arrive
    // is about the number, not about the staging: the operator stays where the
    // field is.
    const { AdminApiError } = adminApi
    vi.mocked(adminApi.apiAdminConfirmKommun).mockRejectedValue(
      new AdminApiError(
        'A Tröskel must be a whole number of votes above zero',
        400,
        'troskel_invalid',
      ),
    )

    const listLoadsBefore = vi.mocked(adminApi.apiAdminMunicipalities).mock.calls.length
    await confirmFromList()

    await waitFor(() => {
      expect(kommunRow('Malmö')).toHaveTextContent(/servern avvisade tröskeln/i)
    })
    expect(
      within(kommunRow('Malmö')).getByLabelText(/tröskel \(antal röster\)/i),
    ).toHaveValue('140')
    // The staging is untouched, so there is nothing to reload and nothing to
    // close: the operator fixes the number where they typed it.
    expect(vi.mocked(adminApi.apiAdminMunicipalities).mock.calls.length).toBe(
      listLoadsBefore + 1,
    )
  })

  it('says the Kommun probably moved its Tröskel when confirming from the list', async () => {
    // The estimate lives in the staging response, and confirming from the list
    // is the second entry point to the same staging. ADR 0010's reading of a
    // weak share belongs to the estimate, not to the form it happens to be
    // shown in.
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([FALUN, MALMO])
    vi.mocked(adminApi.apiAdminStageKommun).mockResolvedValue(
      stageResult({ troskel_estimate: WEAK_ESTIMATE }),
    )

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
    fireEvent.click(screen.getByRole('button', { name: /spara och staga/i }))

    const row = await waitFor(() => {
      const found = kommunRow('Malmö')
      expect(within(found).getByRole('button', { name: /bekräfta tröskel/i })).toBeInTheDocument()
      return found
    })
    fireEvent.click(within(row).getByRole('button', { name: /bekräfta tröskel/i }))

    const listConfirm = kommunRow('Malmö')
    expect(within(listConfirm).getByLabelText(/tröskel \(antal röster\)/i)).toHaveValue('140')
    expect(within(listConfirm).getByText(/ändrat sin tröskel/i)).toBeInTheDocument()
    expect(within(listConfirm).getByText(/mitt förslags estimat/i)).toHaveTextContent(
      '44 av 50 Förslag (88 %)',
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

/** Not Ansluten: it has no labels that hide anything, so the picker leaves it out. */
const GAVLE = {
  ...MALMO,
  municipality_code: 2180,
  safe_name: 'gavle-2180',
  proper_name: 'Gävle',
  unmapped_label_count: 0,
}

describe('FancyCatOps subpages', () => {
  beforeEach(() => {
    vi.mocked(adminApi.getAdminSecret).mockReturnValue('ops-secret')
    vi.mocked(adminApi.apiAdminMunicipalities).mockReset()
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([FALUN, MALMO])
    vi.mocked(adminApi.apiAdminDecisionWorkspace).mockReset()
    vi.mocked(adminApi.apiAdminFlaggedDecisionMappings).mockClear()
    vi.mocked(adminApi.apiAdminForslagstypAnnotationNext).mockClear()
  })

  it('keeps every subpage behind the same secret', () => {
    vi.mocked(adminApi.getAdminSecret).mockReturnValue(null)

    for (const path of [ANSLUT_KOMMUN, ANNOTERING, BESLUTSMAPPNING]) {
      const { unmount } = renderOps(path)
      expect(screen.getByLabelText(/hemlighet/i)).toBeInTheDocument()
      expect(screen.queryByRole('navigation', { name: 'Ops' })).not.toBeInTheDocument()
      unmount()
    }
    // Nothing behind the gate is asked for before it opens.
    expect(adminApi.apiAdminMunicipalities).not.toHaveBeenCalled()
    expect(adminApi.apiAdminFlaggedDecisionMappings).not.toHaveBeenCalled()
    expect(adminApi.apiAdminForslagstypAnnotationNext).not.toHaveBeenCalled()
  })

  it('opens on Anslut kommun and links the three subpages', async () => {
    renderOps()

    expect(await screen.findByRole('heading', { name: /anslut kommun/i })).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: 'Ops' })
    expect(within(nav).getAllByRole('link').map((link) => link.textContent)).toEqual([
      'Anslut kommun',
      'Annotering',
      'Beslutsmappning',
    ])
    expect(within(nav).getByRole('link', { name: 'Anslut kommun' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    // The other subpages are not on this one.
    expect(screen.queryByRole('region', { name: 'Annotering' })).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /^beslutsmappning$/i })).not.toBeInTheDocument()
  })

  it('moves between the subpages without asking for the secret again', async () => {
    renderOps()
    await screen.findByRole('heading', { name: /anslut kommun/i })

    fireEvent.click(screen.getByRole('link', { name: 'Annotering' }))
    expect(await screen.findByRole('region', { name: 'Annotering' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /anslut kommun/i })).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('link', { name: 'Beslutsmappning' }))
    expect(await screen.findByRole('heading', { name: /^beslutsmappning$/i })).toBeInTheDocument()
    expect(screen.queryByLabelText(/hemlighet/i)).not.toBeInTheDocument()
  })
})

/** Falun's workspace: one unmapped label, one with an Utfall, one flagged. */
const FALUN_WORKSPACE: adminApi.OpsDecisionWorkspace = {
  kommun: {
    safe_name: 'falun-2080',
    proper_name: 'Falun',
    troskel: 40,
    troskel_manually_verified: true,
  },
  labels: [
    {
      raw_decision: 'Vilande',
      forslag: 3,
      reached_troskel: 1,
      median_votes: 22,
      example_titles: ['Utegym i parken', 'Fler bänkar'],
      standardized_decision: null,
      utfall: null,
      needs_new_value_note: null,
    },
    {
      raw_decision: 'Avslag',
      forslag: 12,
      reached_troskel: 9,
      median_votes: 55.5,
      example_titles: ['Ny lekplats'],
      standardized_decision: 'Beslut fattat',
      utfall: 'Genomförs ej',
      needs_new_value_note: null,
    },
    {
      raw_decision: 'Utreds',
      forslag: 4,
      reached_troskel: 4,
      median_votes: 80,
      example_titles: [],
      standardized_decision: 'Utredning pågår',
      utfall: null,
      needs_new_value_note: 'Kommunen skiljer på utreds och bereds',
    },
  ],
}

const HIDING_PREVIEW = {
  changing_label: 12,
  becoming_hidden: 12,
  becoming_visible: 0,
  aktiva_affected: 0,
}

describe('FancyCatOps Beslutsmappning', () => {
  beforeEach(() => {
    vi.mocked(adminApi.getAdminSecret).mockReturnValue('ops-secret')
    vi.mocked(adminApi.apiAdminMunicipalities).mockReset()
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([FALUN, MALMO_ANSLUTEN, GAVLE])
    vi.mocked(adminApi.apiAdminDecisionWorkspace).mockReset()
    vi.mocked(adminApi.apiAdminDecisionWorkspace).mockResolvedValue(FALUN_WORKSPACE)
    vi.mocked(adminApi.apiAdminPreviewDecisionDrafts).mockReset()
    vi.mocked(adminApi.apiAdminPreviewDecisionDrafts).mockResolvedValue(HIDING_PREVIEW)
    vi.mocked(adminApi.apiAdminSaveDecisionDrafts).mockReset()
    vi.mocked(adminApi.apiAdminFlaggedDecisionMappings).mockReset()
    vi.mocked(adminApi.apiAdminFlaggedDecisionMappings).mockResolvedValue({
      flagged: [
        {
          municipality_safe_name: 'malmo-1280',
          proper_name: 'Malmö',
          raw_decision: 'Hänskjuten',
          standardized_decision: 'Utredning pågår',
          utfall: null,
          needs_new_value_note: 'Skickad vidare till regionen, inte utredd här',
        },
      ],
    })
  })

  async function openFalun() {
    renderOps(BESLUTSMAPPNING)
    fireEvent.change(await screen.findByLabelText(/^kommun$/i), {
      target: { value: 'falun-2080' },
    })
    return screen.findByRole('region', { name: /beslutsmappning — falun/i })
  }

  /** The row of one raw label in the workspace. */
  function labelRow(raw: string) {
    const row = screen.getByRole('rowheader', { name: raw }).closest('tr')
    expect(row).not.toBeNull()
    return row!
  }

  function draft(
    raw_decision: string,
    standardized_decision: string,
    utfall: string | null = null,
    needs_new_value_note: string | null = null,
  ) {
    return { raw_decision, standardized_decision, utfall, needs_new_value_note }
  }

  it('shows how many labels each Ansluten Kommun still has unmapped', async () => {
    renderOps(BESLUTSMAPPNING)

    const picker = await screen.findByLabelText(/^kommun$/i)
    expect(within(picker).getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Välj kommun…',
      'Falun — 2 omappade',
      'Malmö — 1 omappad',
    ])
  })

  it('shows the Tröskel and every raw label with its Förslag, votes and examples', async () => {
    const region = await openFalun()

    expect(region).toHaveTextContent('Tröskel: 40 röster (bekräftad)')
    const vilande = labelRow('Vilande')
    expect(vilande).toHaveTextContent('Omappad')
    expect(vilande).toHaveTextContent('3 Förslag')
    expect(vilande).toHaveTextContent('1 nådde Tröskeln')
    expect(vilande).toHaveTextContent('median 22 röster')
    expect(vilande).toHaveTextContent('Utegym i parken')
    expect(vilande).toHaveTextContent('Fler bänkar')
    expect(labelRow('Avslag')).toHaveTextContent('median 55,5 röster')
    expect(labelRow('Avslag')).not.toHaveTextContent('Omappad')
    expect(screen.getByLabelText('Status för Avslag')).toHaveValue('Beslut fattat')
    expect(screen.getByLabelText('Utfall för Avslag')).toHaveValue('Genomförs ej')
  })

  it('never shows an unconfirmed Tröskel as the Kommun’s own', async () => {
    vi.mocked(adminApi.apiAdminDecisionWorkspace).mockResolvedValue({
      ...FALUN_WORKSPACE,
      kommun: { ...FALUN_WORKSPACE.kommun, troskel_manually_verified: false },
    })

    const region = await openFalun()

    expect(region).toHaveTextContent('Tröskel: 40 röster (ej bekräftad)')
  })

  it('offers only the Statusar ops may map to, and the four Utfall', async () => {
    await openFalun()

    const status = screen.getByLabelText('Status för Vilande')
    expect(within(status).getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Välj Status…',
      ...adminApi.AVSLUTADE_MAPPING_TARGETS,
    ])
    const utfall = screen.getByLabelText('Utfall för Avslag')
    expect(within(utfall).getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Inget Utfall',
      ...adminApi.UTFALL_TARGETS,
    ])
  })

  it('enables the Utfall selector only with Beslut fattat', async () => {
    await openFalun()
    const status = screen.getByLabelText('Status för Utreds')
    const utfall = screen.getByLabelText('Utfall för Utreds')

    expect(utfall).toBeDisabled()

    fireEvent.change(status, { target: { value: 'Beslut fattat' } })
    expect(utfall).toBeEnabled()
    fireEvent.change(utfall, { target: { value: 'Genomförs delvis' } })
    expect(utfall).toHaveValue('Genomförs delvis')

    // Off Beslut fattat, the Utfall goes with it: it can't be sent beside
    // another Status (ADR 0015).
    fireEvent.change(status, { target: { value: 'Utredning pågår' } })
    expect(utfall).toBeDisabled()
    expect(utfall).toHaveValue('')
  })

  it('keeps edits as drafts until Granska, previews them, and saves them all on Spara', async () => {
    const saved: adminApi.OpsDecisionWorkspace = {
      ...FALUN_WORKSPACE,
      labels: [
        { ...FALUN_WORKSPACE.labels[1], standardized_decision: 'Avvisat utan publicering', utfall: null },
        { ...FALUN_WORKSPACE.labels[0], standardized_decision: 'Beslut fattat', utfall: 'Genomförs' },
        FALUN_WORKSPACE.labels[2],
      ],
    }
    vi.mocked(adminApi.apiAdminSaveDecisionDrafts).mockResolvedValue(saved)
    await openFalun()

    expect(screen.getByRole('button', { name: /granska/i })).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Status för Avslag'), {
      target: { value: 'Avvisat utan publicering' },
    })
    fireEvent.change(screen.getByLabelText('Status för Vilande'), {
      target: { value: 'Beslut fattat' },
    })
    fireEvent.change(screen.getByLabelText('Utfall för Vilande'), {
      target: { value: 'Genomförs' },
    })
    // Drafts only: nothing has left the page.
    expect(adminApi.apiAdminPreviewDecisionDrafts).not.toHaveBeenCalled()
    expect(adminApi.apiAdminSaveDecisionDrafts).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: /granska/i }))

    const drafts = [
      draft('Vilande', 'Beslut fattat', 'Genomförs'),
      draft('Avslag', 'Avvisat utan publicering'),
    ]
    const preview = await screen.findByRole('region', { name: /förhandsgranskning/i })
    expect(adminApi.apiAdminPreviewDecisionDrafts).toHaveBeenCalledWith('falun-2080', drafts)
    expect(preview).toHaveTextContent('12 Förslag byter etikett')
    expect(preview).toHaveTextContent('12 döljs för besökare')
    expect(preview).toHaveTextContent('0 blir synliga')
    expect(preview).toHaveTextContent('Inga Aktiva påverkas')
    expect(adminApi.apiAdminSaveDecisionDrafts).not.toHaveBeenCalled()

    const listLoadsBefore = vi.mocked(adminApi.apiAdminMunicipalities).mock.calls.length
    fireEvent.click(within(preview).getByRole('button', { name: /^spara$/i }))

    await waitFor(() => {
      expect(adminApi.apiAdminSaveDecisionDrafts).toHaveBeenCalledWith('falun-2080', drafts)
    })
    await waitFor(() => {
      expect(screen.queryByRole('region', { name: /förhandsgranskning/i })).not.toBeInTheDocument()
    })
    expect(labelRow('Vilande')).not.toHaveTextContent('Omappad')
    expect(screen.getByLabelText('Status för Avslag')).toHaveValue('Avvisat utan publicering')
    expect(screen.getByRole('button', { name: /granska/i })).toBeDisabled()
    // The picker's counts are the list's, so the list is read again.
    await waitFor(() => {
      expect(vi.mocked(adminApi.apiAdminMunicipalities).mock.calls.length).toBe(listLoadsBefore + 1)
    })
  })

  it('keeps the drafts and saves nothing when the preview is cancelled', async () => {
    await openFalun()
    fireEvent.change(screen.getByLabelText('Status för Avslag'), {
      target: { value: 'Ej längre listad' },
    })
    fireEvent.click(screen.getByRole('button', { name: /granska/i }))
    const preview = await screen.findByRole('region', { name: /förhandsgranskning/i })

    fireEvent.click(within(preview).getByRole('button', { name: /avbryt/i }))

    expect(screen.queryByRole('region', { name: /förhandsgranskning/i })).not.toBeInTheDocument()
    expect(screen.getByLabelText('Status för Avslag')).toHaveValue('Ej längre listad')
    expect(adminApi.apiAdminSaveDecisionDrafts).not.toHaveBeenCalled()
  })

  it('says so when Aktiva are affected', async () => {
    vi.mocked(adminApi.apiAdminPreviewDecisionDrafts).mockResolvedValue({
      changing_label: 3,
      becoming_hidden: 0,
      becoming_visible: 0,
      aktiva_affected: 3,
    })
    await openFalun()
    fireEvent.change(screen.getByLabelText('Status för Utreds'), {
      target: { value: 'Beslut fattat' },
    })
    fireEvent.click(screen.getByRole('button', { name: /granska/i }))

    const preview = await screen.findByRole('region', { name: /förhandsgranskning/i })
    expect(preview).toHaveTextContent('3 Aktiva påverkas')
  })

  it('keeps the drafts, and says nothing was saved, when Spara is refused', async () => {
    vi.mocked(adminApi.apiAdminSaveDecisionDrafts).mockRejectedValue(
      new adminApi.AdminApiError('Avslag: Invalid Status', 400),
    )
    await openFalun()
    fireEvent.change(screen.getByLabelText('Status för Avslag'), {
      target: { value: 'Utredning pågår' },
    })
    fireEvent.click(screen.getByRole('button', { name: /granska/i }))
    const preview = await screen.findByRole('region', { name: /förhandsgranskning/i })

    fireEvent.click(within(preview).getByRole('button', { name: /^spara$/i }))

    expect(await screen.findByText(/inget sparades/i)).toHaveTextContent('Avslag: Invalid Status')
    expect(screen.getByLabelText('Status för Avslag')).toHaveValue('Utredning pågår')
  })

  it('flags a label that fits no value, with a note, mapped to the closest one', async () => {
    await openFalun()
    fireEvent.change(screen.getByLabelText('Status för Vilande'), {
      target: { value: 'Utredning pågår' },
    })
    fireEvent.click(screen.getByLabelText('Behöver nytt värde för Vilande'))

    // A flag is its note: until it says what is missing there is nothing to file.
    expect(screen.getByRole('button', { name: /granska/i })).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Anteckning för Vilande'), {
      target: { value: 'Kommunen har pausat ärendet' },
    })
    fireEvent.click(screen.getByRole('button', { name: /granska/i }))

    await waitFor(() => {
      expect(adminApi.apiAdminPreviewDecisionDrafts).toHaveBeenCalledWith('falun-2080', [
        draft('Vilande', 'Utredning pågår', null, 'Kommunen har pausat ärendet'),
      ])
    })
  })

  it('clears a flag, and its note with it', async () => {
    await openFalun()
    const flag = screen.getByLabelText('Behöver nytt värde för Utreds')
    expect(flag).toBeChecked()
    expect(screen.getByLabelText('Anteckning för Utreds')).toHaveValue(
      'Kommunen skiljer på utreds och bereds',
    )

    fireEvent.click(flag)
    fireEvent.click(screen.getByRole('button', { name: /granska/i }))

    await waitFor(() => {
      expect(adminApi.apiAdminPreviewDecisionDrafts).toHaveBeenCalledWith('falun-2080', [
        draft('Utreds', 'Utredning pågår'),
      ])
    })
  })

  it('lists every flagged label, so the gap becomes an issue', async () => {
    renderOps(BESLUTSMAPPNING)

    const flagged = await screen.findByRole('region', { name: /behöver nytt värde/i })
    await waitFor(() => {
      expect(flagged).toHaveTextContent('Hänskjuten')
    })
    expect(flagged).toHaveTextContent('Malmö')
    expect(flagged).toHaveTextContent('Utredning pågår')
    expect(flagged).toHaveTextContent('Skickad vidare till regionen, inte utredd här')
    // Flagging asks for a value; it never makes one.
    expect(within(flagged).queryByRole('button')).not.toBeInTheDocument()
  })

  it('does not show a late workspace under a later-selected Kommun', async () => {
    let resolveFalun: (workspace: adminApi.OpsDecisionWorkspace) => void = () => {}
    vi.mocked(adminApi.apiAdminDecisionWorkspace).mockImplementation(async (safeName) => {
      if (safeName === 'falun-2080') {
        return new Promise((resolve) => {
          resolveFalun = resolve
        })
      }
      return {
        kommun: { safe_name: 'malmo-1280', proper_name: 'Malmö', troskel: null, troskel_manually_verified: false },
        labels: [
          {
            raw_decision: 'Malmö-etikett',
            forslag: 1,
            reached_troskel: null,
            median_votes: null,
            example_titles: [],
            standardized_decision: null,
            utfall: null,
            needs_new_value_note: null,
          },
        ],
      }
    })

    renderOps(BESLUTSMAPPNING)
    const picker = await screen.findByLabelText(/^kommun$/i)
    fireEvent.change(picker, { target: { value: 'falun-2080' } })
    fireEvent.change(picker, { target: { value: 'malmo-1280' } })

    expect(await screen.findByRole('region', { name: /beslutsmappning — malmö/i })).toBeInTheDocument()
    await act(async () => {
      resolveFalun(FALUN_WORKSPACE)
    })

    expect(screen.getByRole('region', { name: /beslutsmappning — malmö/i })).toBeInTheDocument()
    expect(screen.getByRole('rowheader', { name: 'Malmö-etikett' })).toBeInTheDocument()
    expect(screen.queryByRole('rowheader', { name: 'Vilande' })).not.toBeInTheDocument()
  })
})

describe('FancyCatOps Ämnesannotering', () => {
  const AMNEN = [
    'Bygga och bo',
    'Gata, park och lekplatser',
    'Kultur och fritid',
    'Miljö och hälsa',
    'Skola och utbildning',
    'Trafik och kommunikationer',
    'Trygghet och säkerhet',
    'Turism och näringsliv',
    'Vård och omsorg',
    'Övrigt/Annat',
  ]

  const CARD = {
    proposal_id: '6f1c2a3e-0b4d-4c5e-9f60-7a8b9c0d1e2f',
    title: 'Fler cykelbanor längs älven',
    text: 'Cykelbanan tar slut vid bron. Förlängningen skulle knyta ihop stråket.',
  }

  const NEXT_CARD = {
    proposal_id: '0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d',
    title: 'Utegym i parken',
    text: 'Ett utegym i parken vore bra för alla',
  }

  function annotationState(card: typeof CARD | null, labelled = 0, skipped = 0) {
    return { card, labels: AMNEN, progress: { labelled, skipped } }
  }

  beforeEach(() => {
    vi.mocked(adminApi.getAdminSecret).mockReturnValue('ops-secret')
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([FALUN])
    vi.mocked(adminApi.apiAdminAmneAnnotationNext).mockReset()
    vi.mocked(adminApi.apiAdminAmneAnnotationNext).mockResolvedValue(annotationState(CARD))
    vi.mocked(adminApi.apiAdminAmneAnnotationAnswer).mockReset()
    vi.mocked(adminApi.apiAdminAmneAnnotationAnswer).mockResolvedValue(
      annotationState(NEXT_CARD, 1, 0),
    )
    vi.mocked(adminApi.apiAdminAmneAnnotationUndo).mockReset()
    vi.mocked(adminApi.apiAdminAmneAnnotationUndo).mockResolvedValue(annotationState(CARD))
  })

  function section() {
    return screen.getByRole('region', { name: /ämnesannotering/i })
  }

  /** The area opens on Förslagstyp (Ämne annotating is paused, #112), so switch first. */
  async function openAmne() {
    renderOps(ANNOTERING)
    const area = await screen.findByRole('region', { name: 'Annotering' })
    fireEvent.click(within(area).getByRole('button', { name: 'Ämne' }))
  }

  async function renderCard() {
    await openAmne()
    await waitFor(() => {
      expect(within(section()).getByText(CARD.title)).toBeInTheDocument()
    })
    return section()
  }

  function lastAnswer() {
    const calls = vi.mocked(adminApi.apiAdminAmneAnnotationAnswer).mock.calls
    expect(calls.length).toBeGreaterThan(0)
    return calls.at(-1)![0]
  }

  it('shows the title, the opening text, the ten labels in order and the counts', async () => {
    const region = await renderCard()

    expect(within(region).getByText(CARD.text)).toBeInTheDocument()
    const buttons = within(within(region).getByRole('group', { name: /etikett/i })).getAllByRole(
      'button',
    )
    expect(buttons.map((button) => button.textContent)).toEqual(
      AMNEN.map((label, i) => `${(i + 1) % 10} ${label}`),
    )
    expect(region).toHaveTextContent('Märkta: 0 · Överhoppade: 0')
  })

  it('submits at once when a label is clicked, echoing what the card showed', async () => {
    const region = await renderCard()

    fireEvent.click(within(region).getByRole('button', { name: /kultur och fritid/i }))

    await waitFor(() => {
      expect(within(section()).getByText(NEXT_CARD.title)).toBeInTheDocument()
    })
    expect(lastAnswer()).toEqual({
      proposal_id: CARD.proposal_id,
      outcome: 'labelled',
      label: 'Kultur och fritid',
      unsure: false,
      note: null,
      shown_title: CARD.title,
      shown_text: CARD.text,
    })
    expect(section()).toHaveTextContent('Märkta: 1 · Överhoppade: 0')
  })

  it('submits the matching label on a number key, with unsure and the note', async () => {
    const region = await renderCard()
    fireEvent.click(within(region).getByRole('checkbox', { name: /osäker/i }))
    fireEvent.change(within(region).getByLabelText(/anteckning/i), {
      target: { value: 'nämner en bro' },
    })

    fireEvent.keyDown(document.body, { key: '6' })

    await waitFor(() => {
      expect(adminApi.apiAdminAmneAnnotationAnswer).toHaveBeenCalledTimes(1)
    })
    expect(lastAnswer()).toMatchObject({
      label: 'Trafik och kommunikationer',
      unsure: true,
      note: 'nämner en bro',
    })
    // The next card starts clean.
    await waitFor(() => {
      expect(within(section()).getByRole('checkbox', { name: /osäker/i })).not.toBeChecked()
    })
    expect(within(section()).getByLabelText(/anteckning/i)).toHaveValue('')
  })

  it('picks the tenth label with 0', async () => {
    await renderCard()

    fireEvent.keyDown(document.body, { key: '0' })

    await waitFor(() => {
      expect(adminApi.apiAdminAmneAnnotationAnswer).toHaveBeenCalledTimes(1)
    })
    expect(lastAnswer().label).toBe('Övrigt/Annat')
  })

  it('does not submit while the operator types digits in the note', async () => {
    const region = await renderCard()
    const note = within(region).getByLabelText(/anteckning/i)

    for (const key of ['1', '2', '0']) fireEvent.keyDown(note, { key })

    expect(adminApi.apiAdminAmneAnnotationAnswer).not.toHaveBeenCalled()
  })

  it('files nothing when a digit is pressed while another ops control has focus', async () => {
    await renderCard()
    const navLink = screen.getByRole('link', { name: 'Beslutsmappning' })

    navLink.focus()
    fireEvent.keyDown(navLink, { key: '1' })
    fireEvent.keyDown(screen.getByRole('link', { name: 'Anslut kommun' }), { key: '2' })
    fireEvent.keyDown(screen.getByRole('heading', { name: /^ops$/i }), { key: '3' })

    expect(adminApi.apiAdminAmneAnnotationAnswer).not.toHaveBeenCalled()
  })

  it('still takes a digit when focus is on a control inside the section', async () => {
    const region = await renderCard()
    const skip = within(region).getByRole('button', { name: /hoppa över/i })

    skip.focus()
    fireEvent.keyDown(skip, { key: '3' })

    await waitFor(() => {
      expect(adminApi.apiAdminAmneAnnotationAnswer).toHaveBeenCalledTimes(1)
    })
    expect(lastAnswer().label).toBe('Kultur och fritid')
  })

  it('ignores number keys with a modifier held', async () => {
    await renderCard()

    fireEvent.keyDown(document.body, { key: '1', ctrlKey: true })

    expect(adminApi.apiAdminAmneAnnotationAnswer).not.toHaveBeenCalled()
  })

  it('records a skip with no label', async () => {
    vi.mocked(adminApi.apiAdminAmneAnnotationAnswer).mockResolvedValue(
      annotationState(NEXT_CARD, 0, 1),
    )
    const region = await renderCard()

    fireEvent.click(within(region).getByRole('button', { name: /hoppa över/i }))

    await waitFor(() => {
      expect(section()).toHaveTextContent('Märkta: 0 · Överhoppade: 1')
    })
    expect(lastAnswer()).toMatchObject({
      proposal_id: CARD.proposal_id,
      outcome: 'skipped',
      label: null,
    })
  })

  it('undoes the last answer and shows that Förslag again', async () => {
    const region = await renderCard()
    fireEvent.click(within(region).getByRole('button', { name: /bygga och bo/i }))
    await waitFor(() => {
      expect(within(section()).getByText(NEXT_CARD.title)).toBeInTheDocument()
    })

    fireEvent.click(within(section()).getByRole('button', { name: /ångra/i }))

    await waitFor(() => {
      expect(within(section()).getByText(CARD.title)).toBeInTheDocument()
    })
    expect(adminApi.apiAdminAmneAnnotationUndo).toHaveBeenCalledTimes(1)
    expect(section()).toHaveTextContent('Märkta: 0 · Överhoppade: 0')
  })

  it('offers no undo before anything is answered', async () => {
    const region = await renderCard()

    expect(within(region).getByRole('button', { name: /ångra/i })).toBeDisabled()
  })

  it('says plainly when nothing is left', async () => {
    vi.mocked(adminApi.apiAdminAmneAnnotationNext).mockResolvedValue(annotationState(null, 7181, 12))

    await openAmne()

    await waitFor(() => {
      expect(within(section()).getByText(/inget kvar/i)).toBeInTheDocument()
    })
    expect(within(section()).queryByRole('group', { name: /etikett/i })).not.toBeInTheDocument()
    fireEvent.keyDown(document.body, { key: '1' })
    expect(adminApi.apiAdminAmneAnnotationAnswer).not.toHaveBeenCalled()
  })

  it('renders nothing Kommun-identifying, even if the server sent it', async () => {
    // A backend regression that leaked the Kommun, the Gäller label or the
    // current Ämne onto the card must still not reach the screen or the answer.
    vi.mocked(adminApi.apiAdminAmneAnnotationNext).mockResolvedValue({
      ...annotationState(CARD),
      card: {
        ...CARD,
        municipality_safe_name: 'goteborg-1480',
        matter_id: 'matter-1480',
        concerns: 'Gäller-etikett',
        amne: 'Nuvarande-ämne',
        proper_name: 'Göteborg',
      } as typeof CARD,
    })
    const region = await renderCard()

    for (const leak of ['goteborg', 'Göteborg', 'matter-1480', 'Gäller-etikett', 'Nuvarande-ämne']) {
      expect(region.textContent).not.toContain(leak)
    }
    fireEvent.keyDown(document.body, { key: '1' })
    await waitFor(() => {
      expect(adminApi.apiAdminAmneAnnotationAnswer).toHaveBeenCalledTimes(1)
    })
    expect(Object.keys(lastAnswer()).sort()).toEqual([
      'label',
      'note',
      'outcome',
      'proposal_id',
      'shown_text',
      'shown_title',
      'unsure',
    ])
  })
})

describe('FancyCatOps Förslagstyp', () => {
  const FORSLAGSTYPER = ['E-förslag', 'Synpunkt', 'Felanmälan', 'Fråga']

  const CARD = {
    proposal_id: '6f1c2a3e-0b4d-4c5e-9f60-7a8b9c0d1e2f',
    title: 'Gatlampan på Storgatan är trasig',
    text: 'Lampan utanför nummer 12 har varit släckt i en månad. Det är mörkt på kvällarna.',
  }

  const NEXT_CARD = {
    proposal_id: '0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d',
    title: 'Utegym i parken',
    text: 'Ett utegym i parken vore bra för alla',
  }

  function forslagstypState(card: typeof CARD | null, labelled = 0, skipped = 0) {
    return { card, labels: FORSLAGSTYPER, progress: { labelled, skipped } }
  }

  beforeEach(() => {
    vi.mocked(adminApi.getAdminSecret).mockReturnValue('ops-secret')
    vi.mocked(adminApi.apiAdminMunicipalities).mockResolvedValue([FALUN])
    vi.mocked(adminApi.apiAdminAmneAnnotationNext).mockReset()
    vi.mocked(adminApi.apiAdminAmneAnnotationNext).mockResolvedValue({
      card: null,
      labels: [],
      progress: { labelled: 0, skipped: 0 },
    })
    vi.mocked(adminApi.apiAdminAmneAnnotationAnswer).mockReset()
    vi.mocked(adminApi.apiAdminForslagstypAnnotationNext).mockReset()
    vi.mocked(adminApi.apiAdminForslagstypAnnotationNext).mockResolvedValue(forslagstypState(CARD))
    vi.mocked(adminApi.apiAdminForslagstypAnnotationAnswer).mockReset()
    vi.mocked(adminApi.apiAdminForslagstypAnnotationAnswer).mockResolvedValue(
      forslagstypState(NEXT_CARD, 1, 0),
    )
    vi.mocked(adminApi.apiAdminForslagstypAnnotationUndo).mockReset()
    vi.mocked(adminApi.apiAdminForslagstypAnnotationUndo).mockResolvedValue(forslagstypState(CARD))
  })

  function annotationArea() {
    return screen.getByRole('region', { name: 'Annotering' })
  }

  function queue() {
    return screen.getByRole('region', { name: 'Förslagstyp' })
  }

  function modeButton(name: string) {
    return within(annotationArea()).getByRole('button', { name })
  }

  async function renderForslagstyp() {
    renderOps(ANNOTERING)
    await waitFor(() => {
      expect(within(queue()).getByText(CARD.title)).toBeInTheDocument()
    })
    return queue()
  }

  function lastAnswer() {
    const calls = vi.mocked(adminApi.apiAdminForslagstypAnnotationAnswer).mock.calls
    expect(calls.length).toBeGreaterThan(0)
    return calls.at(-1)![0]
  }

  it('opens on Förslagstyp, and leaves the paused Ämne queue alone until asked', async () => {
    renderOps(ANNOTERING)

    await waitFor(() => {
      expect(within(queue()).getByText(CARD.title)).toBeInTheDocument()
    })
    expect(modeButton('Förslagstyp')).toHaveAttribute('aria-pressed', 'true')
    expect(modeButton('Ämne')).toHaveAttribute('aria-pressed', 'false')
    expect(screen.queryByRole('region', { name: /ämnesannotering/i })).not.toBeInTheDocument()
    expect(adminApi.apiAdminAmneAnnotationNext).not.toHaveBeenCalled()

    // A digit on the page body answers the Förslagstyp card, never the Ämne queue.
    fireEvent.keyDown(document.body, { key: '1' })
    await waitFor(() => {
      expect(adminApi.apiAdminForslagstypAnnotationAnswer).toHaveBeenCalledTimes(1)
    })
    expect(adminApi.apiAdminAmneAnnotationAnswer).not.toHaveBeenCalled()

    fireEvent.click(modeButton('Ämne'))

    await waitFor(() => {
      expect(screen.getByRole('region', { name: /ämnesannotering/i })).toBeInTheDocument()
    })
    expect(modeButton('Ämne')).toHaveAttribute('aria-pressed', 'true')
    expect(adminApi.apiAdminAmneAnnotationNext).toHaveBeenCalledTimes(1)
  })

  it('shows the title, the opening text, the four Förslagstyper on keys 1–4 and the counts', async () => {
    const region = await renderForslagstyp()

    expect(within(region).getByText(CARD.text)).toBeInTheDocument()
    const buttons = within(within(region).getByRole('group', { name: /etikett/i })).getAllByRole(
      'button',
    )
    expect(buttons.map((button) => button.textContent)).toEqual([
      '1 E-förslag',
      '2 Synpunkt',
      '3 Felanmälan',
      '4 Fråga',
    ])
    expect(region).toHaveTextContent('Märkta: 0 · Överhoppade: 0')
  })

  it('submits the matching Förslagstyp on a number key, with unsure and the note', async () => {
    const region = await renderForslagstyp()
    fireEvent.click(within(region).getByRole('checkbox', { name: /osäker/i }))
    fireEvent.change(within(region).getByLabelText(/anteckning/i), {
      target: { value: 'låter som en felanmälan' },
    })

    fireEvent.keyDown(document.body, { key: '3' })

    await waitFor(() => {
      expect(within(queue()).getByText(NEXT_CARD.title)).toBeInTheDocument()
    })
    expect(adminApi.apiAdminForslagstypAnnotationAnswer).toHaveBeenCalledTimes(1)
    expect(lastAnswer()).toEqual({
      proposal_id: CARD.proposal_id,
      outcome: 'labelled',
      label: 'Felanmälan',
      unsure: true,
      note: 'låter som en felanmälan',
      shown_title: CARD.title,
      shown_text: CARD.text,
    })
    expect(adminApi.apiAdminAmneAnnotationAnswer).not.toHaveBeenCalled()
    expect(within(queue()).getByLabelText(/anteckning/i)).toHaveValue('')
  })

  it('submits at once when a Förslagstyp is clicked', async () => {
    const region = await renderForslagstyp()

    fireEvent.click(within(region).getByRole('button', { name: /e-förslag/i }))

    await waitFor(() => {
      expect(adminApi.apiAdminForslagstypAnnotationAnswer).toHaveBeenCalledTimes(1)
    })
    expect(lastAnswer()).toMatchObject({ outcome: 'labelled', label: 'E-förslag' })
  })

  it('answers the card on screen when a digit follows the next card at once', async () => {
    // Bound after the card was shown, a digit pressed in between reached the
    // previous card's handler: a second answer on the Förslag just answered.
    const region = await renderForslagstyp()
    fireEvent.click(within(region).getByRole('button', { name: /synpunkt/i }))
    await waitFor(() => {
      expect(within(queue()).getByText(NEXT_CARD.title)).toBeInTheDocument()
    })

    fireEvent.keyDown(document.body, { key: '4' })

    await waitFor(() => {
      expect(adminApi.apiAdminForslagstypAnnotationAnswer).toHaveBeenCalledTimes(2)
    })
    expect(lastAnswer()).toMatchObject({ proposal_id: NEXT_CARD.proposal_id, label: 'Fråga' })
  })

  it('ignores 5–9 and 0: there are only four Förslagstyper', async () => {
    await renderForslagstyp()

    for (const key of ['5', '9', '0']) fireEvent.keyDown(document.body, { key })

    expect(adminApi.apiAdminForslagstypAnnotationAnswer).not.toHaveBeenCalled()
  })

  it('does not submit while the operator types digits in the note', async () => {
    const region = await renderForslagstyp()
    const note = within(region).getByLabelText(/anteckning/i)

    for (const key of ['1', '2', '4']) fireEvent.keyDown(note, { key })

    expect(adminApi.apiAdminForslagstypAnnotationAnswer).not.toHaveBeenCalled()
  })

  it('files nothing when a digit is pressed while another ops control has focus', async () => {
    await renderForslagstyp()
    const navLink = screen.getByRole('link', { name: 'Beslutsmappning' })

    navLink.focus()
    fireEvent.keyDown(navLink, { key: '1' })
    fireEvent.keyDown(screen.getByRole('heading', { name: /^ops$/i }), { key: '2' })

    expect(adminApi.apiAdminForslagstypAnnotationAnswer).not.toHaveBeenCalled()
  })

  it('takes a digit with focus on the mode switch, which is inside the annotation area', async () => {
    await renderForslagstyp()
    const switchButton = modeButton('Förslagstyp')

    switchButton.focus()
    fireEvent.keyDown(switchButton, { key: '2' })

    await waitFor(() => {
      expect(adminApi.apiAdminForslagstypAnnotationAnswer).toHaveBeenCalledTimes(1)
    })
    expect(lastAnswer().label).toBe('Synpunkt')
  })

  it('records a skip with no label', async () => {
    vi.mocked(adminApi.apiAdminForslagstypAnnotationAnswer).mockResolvedValue(
      forslagstypState(NEXT_CARD, 0, 1),
    )
    const region = await renderForslagstyp()

    fireEvent.click(within(region).getByRole('button', { name: /hoppa över/i }))

    await waitFor(() => {
      expect(queue()).toHaveTextContent('Märkta: 0 · Överhoppade: 1')
    })
    expect(lastAnswer()).toMatchObject({
      proposal_id: CARD.proposal_id,
      outcome: 'skipped',
      label: null,
    })
  })

  it('undoes the last answer and shows that Förslag again', async () => {
    const region = await renderForslagstyp()
    fireEvent.click(within(region).getByRole('button', { name: /fråga/i }))
    await waitFor(() => {
      expect(within(queue()).getByText(NEXT_CARD.title)).toBeInTheDocument()
    })

    fireEvent.click(within(queue()).getByRole('button', { name: /ångra/i }))

    await waitFor(() => {
      expect(within(queue()).getByText(CARD.title)).toBeInTheDocument()
    })
    expect(adminApi.apiAdminForslagstypAnnotationUndo).toHaveBeenCalledTimes(1)
    expect(adminApi.apiAdminAmneAnnotationUndo).not.toHaveBeenCalled()
  })

  it('renders nothing Kommun-identifying, and no Status or Utfall, even if the server sent it', async () => {
    vi.mocked(adminApi.apiAdminForslagstypAnnotationNext).mockResolvedValue({
      ...forslagstypState(CARD),
      card: {
        ...CARD,
        municipality_safe_name: 'goteborg-1480',
        matter_id: 'matter-1480',
        proper_name: 'Göteborg',
        raw_decision: 'Hanteras som en fråga, synpunkt eller felanmälan',
        standardized_decision: 'Beslut fattat',
        utfall: 'Genomförs delvis',
      } as typeof CARD,
    })
    const region = await renderForslagstyp()

    for (const leak of ['goteborg', 'Göteborg', 'matter-1480', 'Hanteras som', 'Beslut fattat', 'Genomförs delvis']) {
      expect(region.textContent).not.toContain(leak)
    }
    fireEvent.keyDown(document.body, { key: '1' })
    await waitFor(() => {
      expect(adminApi.apiAdminForslagstypAnnotationAnswer).toHaveBeenCalledTimes(1)
    })
    expect(Object.keys(lastAnswer()).sort()).toEqual([
      'label',
      'note',
      'outcome',
      'proposal_id',
      'shown_text',
      'shown_title',
      'unsure',
    ])
  })
})
