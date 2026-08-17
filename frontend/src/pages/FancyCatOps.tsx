import { useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  apiAdminConnectKommun,
  apiAdminMunicipalities,
  extractServiceId,
  getAdminSecret,
  isConnectFormKommun,
  setAdminSecret,
  type ConnectKommunResult,
  type OpsMunicipality,
} from '../lib/adminApi'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, spacing, typography } from '../theme'

const CONNECT_EXAMPLE = {
  properName: 'Gävle',
  baseUrl: 'https://sjalvservice.gavle.se/forslag/',
  serviceId: '1274',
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
  const [manualThreshold, setManualThreshold] = useState('')
  const [thresholdVerified, setThresholdVerified] = useState(false)
  const [result, setResult] = useState<ConnectKommunResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!selected) return
    setBaseUrl(selected.base_url ?? '')
    setServiceId(extractServiceId(selected))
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
        <code>{CONNECT_EXAMPLE.serviceId}</code> → activedata/archiveddata under samma
        host.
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
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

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
                {kommun.proper_name}
                {' — '}
                {kommun.in_system ? 'Ansluten' : 'Ej ansluten'}
              </li>
            ))}
          </ul>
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
    </div>
  )
}
