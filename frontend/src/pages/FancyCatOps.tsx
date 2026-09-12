import { useEffect, useState, type FormEvent } from 'react'
import { Navigate, NavLink, Route, Routes } from 'react-router-dom'
import {
  apiAdminMunicipalities,
  getAdminSecret,
  setAdminSecret,
  type ConnectKommunResult,
  type OpsMunicipality,
} from '../lib/adminApi'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, spacing, typography } from '../theme'
import AnnoteringPage from './ops/AnnoteringPage'
import AnslutKommunPage from './ops/AnslutKommunPage'
import BeslutsmappningPage from './ops/BeslutsmappningPage'

const OPS_BASE = '/fancy-cat-ops'

/** Ops-sidans tre undersidor, i navigeringens ordning. */
const SUBPAGES = [
  { path: 'anslut-kommun', label: 'Anslut kommun' },
  { path: 'annotering', label: 'Annotering' },
  { path: 'beslutsmappning', label: 'Beslutsmappning' },
] as const

const DEFAULT_SUBPAGE = `${OPS_BASE}/${SUBPAGES[0].path}`

/**
 * Ops-skalet: hemligheten, navigeringen och de tre undersidorna.
 *
 * Alla undersidor ligger bakom samma `ADMIN_SECRET`. Kommunlistan är det som
 * låser upp — den hämtas med hemligheten, och ingen undersida renderas förrän
 * den kommit — och den delas av Anslut kommun och Beslutsmappning.
 *
 * Skalet äger också det som ska överleva att operatören byter undersida:
 * vad staging svarade (estimatet finns bara där) och avvisade bekräftelser.
 */
export default function FancyCatOps() {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const [secret, setSecret] = useState('')
  const [kommuner, setKommuner] = useState<OpsMunicipality[] | null>(null)
  // Vad staging svarade, per kommun, i den här sessionen. Estimatet finns bara
  // i det svaret — listan bär det inte — så bekräftelsen kan förifyllas från
  // det så länge fliken är öppen.
  const [stagings, setStagings] = useState<Record<string, ConnectKommunResult>>({})
  // Ett avvisat bekräftande, per kommun: stagingen är slut och formuläret som
  // visade felet är borta, men operatören måste ändå få veta vilket av lägena
  // det var — särskilt om Förslagen togs bort eller behölls.
  const [confirmRefusals, setConfirmRefusals] = useState<Record<string, string>>({})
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

  async function refreshKommuner() {
    try {
      setKommuner(await apiAdminMunicipalities())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kunde inte ladda om kommunerna')
    }
  }

  function mergeKommun(updated: OpsMunicipality) {
    setKommuner((current) =>
      current
        ? current.map((row) => (row.safe_name === updated.safe_name ? { ...row, ...updated } : row))
        : current,
    )
  }

  function forgetStaging(safeName: string) {
    setStagings((current) => {
      const rest = { ...current }
      delete rest[safeName]
      return rest
    })
  }

  function handleStaged(staged: ConnectKommunResult) {
    setStagings((current) => ({ ...current, [staged.safe_name]: staged }))
    setConfirmRefusals((current) => {
      const rest = { ...current }
      delete rest[staged.safe_name]
      return rest
    })
    mergeKommun(staged)
  }

  function handleConfirmed(updated: OpsMunicipality) {
    // Stagingen är över: estimatet hörde till den, och raden bär nu en
    // bekräftad Tröskel i stället.
    forgetStaging(updated.safe_name)
    mergeKommun(updated)
  }

  /**
   * Servern avvisade ett bekräftande därför att stagingen inte längre finns.
   *
   * Två saker måste hända, och förut hände ingen av dem: beskedet ska synas
   * någonstans som överlever att formuläret stängs, och listan ska laddas om.
   * Utan omladdningen fortsätter den inaktuella raden att erbjuda *Bekräfta
   * Tröskel* för en staging som är slut.
   */
  function handleStagingEnded(safeName: string, message: string) {
    forgetStaging(safeName)
    setConfirmRefusals((current) => ({ ...current, [safeName]: message }))
    void refreshKommuner()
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
          <nav
            aria-label="Ops"
            style={{ display: 'flex', gap: spacing.lg, marginBottom: spacing.xl }}
          >
            {SUBPAGES.map((subpage) => (
              <NavLink
                key={subpage.path}
                to={`${OPS_BASE}/${subpage.path}`}
                style={({ isActive }) => ({
                  color: colors.textDefault,
                  fontWeight: isActive ? 700 : 400,
                })}
              >
                {subpage.label}
              </NavLink>
            ))}
          </nav>
          <Routes>
            <Route index element={<Navigate to={DEFAULT_SUBPAGE} replace />} />
            <Route
              path="anslut-kommun"
              element={
                <AnslutKommunPage
                  kommuner={kommuner}
                  stagings={stagings}
                  refusals={confirmRefusals}
                  onStaged={handleStaged}
                  onConfirmed={handleConfirmed}
                  onStagingEnded={handleStagingEnded}
                />
              }
            />
            <Route path="annotering" element={<AnnoteringPage />} />
            <Route
              path="beslutsmappning"
              element={
                <BeslutsmappningPage kommuner={kommuner} onSaved={() => void refreshKommuner()} />
              }
            />
            <Route path="*" element={<Navigate to={DEFAULT_SUBPAGE} replace />} />
          </Routes>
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
