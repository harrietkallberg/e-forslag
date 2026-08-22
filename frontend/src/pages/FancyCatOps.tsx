import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import {
  apiAdminConnectKommun,
  apiAdminDecisionWorkspace,
  apiAdminMunicipalities,
  apiAdminUpsertDecisionMapping,
  AVSLUTADE_MAPPING_TARGETS,
  extractFeedPath,
  extractServiceId,
  getAdminSecret,
  isConnectFormKommun,
  setAdminSecret,
  type ConnectKommunResult,
  type OpsDecisionWorkspace,
  type OpsMunicipality,
} from '../lib/adminApi'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, spacing, typography } from '../theme'

const CONNECT_EXAMPLE = {
  properName: 'Gävle',
  baseUrl: 'https://sjalvservice.gavle.se/forslag/',
  serviceId: '1274',
}

function MappingTargetsSelect({
  id,
  value,
  onChange,
}: {
  id: string
  value: string
  onChange: (value: string) => void
}) {
  return (
    <select id={id} value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">Välj Status…</option>
      {AVSLUTADE_MAPPING_TARGETS.map((status) => (
        <option key={status} value={status}>
          {status}
        </option>
      ))}
    </select>
  )
}

function ConnectKommunPanel({
  kommuner,
  onUpdated,
}: {
  kommuner: OpsMunicipality[]
  onUpdated: (updated: ConnectKommunResult) => void
}) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const connectable = useMemo(
    () => kommuner.filter(isConnectFormKommun).sort((a, b) => a.proper_name.localeCompare(b.proper_name, 'sv')),
    [kommuner],
  )
  const [selectedSafeName, setSelectedSafeName] = useState(connectable[0]?.safe_name ?? '')
  const selected = connectable.find((k) => k.safe_name === selectedSafeName) ?? null

  const [baseUrl, setBaseUrl] = useState('')
  const [serviceId, setServiceId] = useState('')
  const [activeFeedPath, setActiveFeedPath] = useState('activedata')
  const [archivedFeedPath, setArchivedFeedPath] = useState('archiveddata')
  const [manualThreshold, setManualThreshold] = useState('')
  const [thresholdVerified, setThresholdVerified] = useState(false)
  const [result, setResult] = useState<ConnectKommunResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!selected) return
    setBaseUrl(selected.base_url ?? '')
    setServiceId(extractServiceId(selected))
    setActiveFeedPath(extractFeedPath(selected.active_url, selected.base_url, 'activedata'))
    setArchivedFeedPath(extractFeedPath(selected.archived_url, selected.base_url, 'archiveddata'))
    setManualThreshold(
      selected.voting_threshold != null ? String(selected.voting_threshold) : '',
    )
    setThresholdVerified(selected.voting_threshold_manually_verified)
    setResult(null)
    setError(null)
  }, [selectedSafeName, selected])

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!selected) return
    setLoading(true)
    setError(null)
    setResult(null)
    try {
      const parsedThreshold =
        manualThreshold.trim() === '' ? null : Number(manualThreshold)
      const response = await apiAdminConnectKommun(selected.safe_name, {
        base_url: baseUrl.trim(),
        service_id: serviceId.trim(),
        active_feed_path: activeFeedPath.trim(),
        archived_feed_path: archivedFeedPath.trim(),
        voting_threshold: Number.isFinite(parsedThreshold) ? parsedThreshold : null,
        voting_threshold_manually_verified: thresholdVerified,
      })
      setResult(response)
      onUpdated(response)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kunde inte ansluta')
    } finally {
      setLoading(false)
    }
  }

  if (connectable.length === 0) return null

  return (
    <section style={{ marginBottom: spacing.xxxl, maxWidth: 640 }}>
      <h2 style={{ fontSize: 18, marginBottom: spacing.md }}>Anslut kommun</h2>
      <p style={{ marginBottom: spacing.md, color: colors.textMuted }}>
        Standard e-tjänst: ange <code>base_url</code> och service-id. Exempel (
        {CONNECT_EXAMPLE.properName}): base{' '}
        <code>{CONNECT_EXAMPLE.baseUrl}</code>, service-id{' '}
        <code>{CONNECT_EXAMPLE.serviceId}</code> → relativa feed-sökvägar under samma
        host (standard: activedata/archiveddata).
      </p>
      <form onSubmit={save}>
        <label htmlFor="connect-kommun">Kommun</label>
        <select
          id="connect-kommun"
          value={selectedSafeName}
          onChange={(event) => setSelectedSafeName(event.target.value)}
          style={{ display: 'block', marginTop: spacing.sm, marginBottom: spacing.md }}
        >
          {connectable.map((kommun) => (
            <option key={kommun.safe_name} value={kommun.safe_name}>
              {kommun.proper_name}
              {kommun.in_system ? ' (Ansluten)' : ''}
            </option>
          ))}
        </select>

        <label htmlFor="connect-base-url">base_url</label>
        <input
          id="connect-base-url"
          type="url"
          value={baseUrl}
          onChange={(event) => setBaseUrl(event.target.value)}
          required
          style={{ display: 'block', width: '100%', marginTop: spacing.sm, marginBottom: spacing.md }}
        />

        <label htmlFor="connect-service-id">Service-id</label>
        <input
          id="connect-service-id"
          inputMode="numeric"
          value={serviceId}
          onChange={(event) => setServiceId(event.target.value)}
          required
          style={{ display: 'block', width: '100%', marginTop: spacing.sm, marginBottom: spacing.md }}
        />

        <label htmlFor="connect-active-feed-path">Aktiv feed-sökväg</label>
        <input
          id="connect-active-feed-path"
          value={activeFeedPath}
          onChange={(event) => setActiveFeedPath(event.target.value)}
          required
          style={{ display: 'block', width: '100%', marginTop: spacing.sm, marginBottom: spacing.md }}
        />

        <label htmlFor="connect-archived-feed-path">Arkiverad feed-sökväg</label>
        <input
          id="connect-archived-feed-path"
          value={archivedFeedPath}
          onChange={(event) => setArchivedFeedPath(event.target.value)}
          required
          style={{ display: 'block', width: '100%', marginTop: spacing.sm, marginBottom: spacing.md }}
        />

        <fieldset style={{ border: 'none', padding: 0, marginBottom: spacing.md }}>
          <legend style={{ marginBottom: spacing.sm }}>Rösttröskel</legend>
          <label htmlFor="connect-threshold">Tröskel (om inferens misslyckas)</label>
          <input
            id="connect-threshold"
            inputMode="numeric"
            value={manualThreshold}
            onChange={(event) => setManualThreshold(event.target.value)}
            style={{ display: 'block', width: '100%', marginTop: spacing.sm, marginBottom: spacing.sm }}
          />
          <label style={{ display: 'flex', gap: spacing.sm, alignItems: 'center' }}>
            <input
              type="checkbox"
              checked={thresholdVerified}
              onChange={(event) => setThresholdVerified(event.target.checked)}
            />
            Manuellt verifierad tröskel
          </label>
        </fieldset>

        <button type="submit" disabled={loading}>
          {loading ? 'Synkar…' : 'Spara och synka'}
        </button>
      </form>

      {error ? <p style={{ color: colors.errorText }}>{error}</p> : null}
      {result?.sync_error ? (
        <p style={{ color: colors.errorText }}>
          Sync misslyckades: {result.sync_error}. URL:er sparade — försök igen.
        </p>
      ) : null}
      {result && !result.sync_error ? (
        <p style={{ color: colors.accentGreen }}>
          Sync lyckades. {result.in_system ? 'Kommunen är Ansluten.' : 'Kommunen är inte Ansluten än.'}
        </p>
      ) : null}
      {result?.threshold_inference ? (
        <p>
          Tröskel-inferens:{' '}
          {result.threshold_inference === 'success'
            ? `lyckades (${result.voting_threshold ?? result.inferred_voting_threshold})`
            : 'misslyckades — ange verifierad tröskel ovan'}
        </p>
      ) : null}
    </section>
  )
}

export default function FancyCatOps() {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const [secret, setSecret] = useState('')
  const [kommuner, setKommuner] = useState<OpsMunicipality[] | null>(null)
  const [selectedKommun, setSelectedKommun] = useState<OpsMunicipality | null>(null)
  const [workspace, setWorkspace] = useState<OpsDecisionWorkspace | null>(null)
  const [draftStatus, setDraftStatus] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [savingRaw, setSavingRaw] = useState<string | null>(null)
  const workspaceLoadId = useRef(0)

  useEffect(() => {
    if (!getAdminSecret()) return
    let cancelled = false
    setLoading(true)
    apiAdminMunicipalities()
      .then((rows) => {
        if (!cancelled) setKommuner(rows)
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setKommuner(null)
          setError(err instanceof Error ? err.message : 'Kunde inte låsa upp')
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  async function loadWorkspace(kommun: OpsMunicipality) {
    const loadId = ++workspaceLoadId.current
    setError(null)
    setLoading(true)
    setSelectedKommun(kommun)
    setWorkspace(null)
    setDraftStatus({})
    try {
      const data = await apiAdminDecisionWorkspace(kommun.safe_name)
      if (loadId !== workspaceLoadId.current) return
      setWorkspace(data)
      const drafts: Record<string, string> = {}
      for (const mapping of data.mappings) {
        drafts[mapping.raw_decision] = mapping.standardized_decision
      }
      for (const raw of data.unmapped) {
        drafts[raw] = ''
      }
      setDraftStatus(drafts)
    } catch (err) {
      if (loadId !== workspaceLoadId.current) return
      setSelectedKommun(null)
      setError(err instanceof Error ? err.message : 'Kunde inte ladda mappningar')
    } finally {
      if (loadId === workspaceLoadId.current) setLoading(false)
    }
  }

  async function unlock(event: FormEvent) {
    event.preventDefault()
    setError(null)
    setLoading(true)
    try {
      const rows = await apiAdminMunicipalities(secret)
      setAdminSecret(secret)
      setKommuner(rows)
    } catch (err) {
      setKommuner(null)
      setError(err instanceof Error ? err.message : 'Kunde inte låsa upp')
    } finally {
      setLoading(false)
    }
  }

  async function saveMapping(rawDecision: string) {
    if (!selectedKommun) return
    const loadId = workspaceLoadId.current
    const standardizedDecision = draftStatus[rawDecision]
    if (!standardizedDecision) return
    setError(null)
    setSavingRaw(rawDecision)
    try {
      const data = await apiAdminUpsertDecisionMapping(
        selectedKommun.safe_name,
        rawDecision,
        standardizedDecision,
      )
      if (loadId !== workspaceLoadId.current) return
      setWorkspace(data)
      const drafts: Record<string, string> = {}
      for (const mapping of data.mappings) {
        drafts[mapping.raw_decision] = mapping.standardized_decision
      }
      for (const raw of data.unmapped) {
        drafts[raw] = ''
      }
      setDraftStatus(drafts)
      const refreshed = await apiAdminMunicipalities()
      if (loadId !== workspaceLoadId.current) return
      setKommuner(refreshed)
    } catch (err) {
      if (loadId !== workspaceLoadId.current) return
      setError(err instanceof Error ? err.message : 'Kunde inte spara mappning')
    } finally {
      setSavingRaw(null)
    }
  }

  function handleConnectUpdated(updated: ConnectKommunResult) {
    setKommuner((current) =>
      current
        ? current.map((row) => (row.safe_name === updated.safe_name ? { ...row, ...updated } : row))
        : current,
    )
  }

  return (
    <div
      style={{
        minHeight: '100vh',
        padding: spacing.xxxl,
        fontFamily: typography.fontFamily,
        background: colors.surfaceBase,
        color: colors.textDefault,
      }}
    >
      <h1 style={{ fontSize: 22, marginBottom: spacing.lg }}>Ops</h1>
      {kommuner ? (
        <>
          <ConnectKommunPanel kommuner={kommuner} onUpdated={handleConnectUpdated} />
          <h2 style={{ fontSize: 18, marginBottom: spacing.md }}>Kommuner</h2>
          <ul>
            {kommuner.map((kommun) => (
              <li key={kommun.safe_name}>
                {kommun.in_system ? (
                  <button
                    type="button"
                    onClick={() => loadWorkspace(kommun)}
                    aria-pressed={selectedKommun?.safe_name === kommun.safe_name}
                  >
                    {kommun.proper_name}
                    {' — Ansluten'}
                    {kommun.has_unmapped_decisions ? ' — omappade' : ''}
                  </button>
                ) : (
                  <>
                    {kommun.proper_name}
                    {' — Ej ansluten'}
                  </>
                )}
              </li>
            ))}
          </ul>
          {selectedKommun && workspace ? (
            <section
              aria-labelledby="ops-decision-heading"
              style={{ marginTop: spacing.xl }}
            >
              <h2 id="ops-decision-heading" style={{ fontSize: 18 }}>
                Beslutsmappning — {selectedKommun.proper_name}
              </h2>
              {workspace.mappings.length > 0 ? (
                <div>
                  <h3 style={{ fontSize: 16 }}>Befintliga mappningar</h3>
                  <ul>
                    {workspace.mappings.map((mapping) => (
                      <li key={mapping.raw_decision}>
                        <label htmlFor={`map-${mapping.raw_decision}`}>
                          {mapping.raw_decision}
                        </label>
                        <MappingTargetsSelect
                          id={`map-${mapping.raw_decision}`}
                          value={draftStatus[mapping.raw_decision] ?? ''}
                          onChange={(value) =>
                            setDraftStatus((prev) => ({
                              ...prev,
                              [mapping.raw_decision]: value,
                            }))
                          }
                        />
                        <button
                          type="button"
                          disabled={
                            savingRaw === mapping.raw_decision ||
                            !draftStatus[mapping.raw_decision]
                          }
                          onClick={() => saveMapping(mapping.raw_decision)}
                        >
                          Spara
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {workspace.unmapped.length > 0 ? (
                <div style={{ marginTop: spacing.lg }}>
                  <h3 style={{ fontSize: 16 }}>Omappade råetiketter</h3>
                  <ul>
                    {workspace.unmapped.map((rawDecision) => (
                      <li key={rawDecision}>
                        <label htmlFor={`unmap-${rawDecision}`}>{rawDecision}</label>
                        <MappingTargetsSelect
                          id={`unmap-${rawDecision}`}
                          value={draftStatus[rawDecision] ?? ''}
                          onChange={(value) =>
                            setDraftStatus((prev) => ({
                              ...prev,
                              [rawDecision]: value,
                            }))
                          }
                        />
                        <button
                          type="button"
                          disabled={
                            savingRaw === rawDecision || !draftStatus[rawDecision]
                          }
                          onClick={() => saveMapping(rawDecision)}
                        >
                          Spara
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {workspace.mappings.length === 0 && workspace.unmapped.length === 0 ? (
                <p>Inga råetiketter att mappa för den här kommunen.</p>
              ) : null}
            </section>
          ) : null}
        </>
      ) : (
        <form onSubmit={unlock}>
          <label htmlFor="ops-secret">Delad hemlighet</label>
          <input
            id="ops-secret"
            type="password"
            value={secret}
            onChange={(event) => setSecret(event.target.value)}
            autoComplete="off"
            style={{ display: 'block', marginTop: spacing.sm }}
          />
          <button type="submit" style={{ marginTop: spacing.md }} disabled={loading}>
            Lås upp
          </button>
          {error ? <p>{error}</p> : null}
        </form>
      )}
      {kommuner && error ? <p>{error}</p> : null}
    </div>
  )
}
