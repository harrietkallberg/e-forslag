import { useEffect, useState, type FormEvent } from 'react'
import {
  apiAdminMunicipalities,
  getAdminSecret,
  setAdminSecret,
  type OpsMunicipality,
} from '../lib/adminApi'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, spacing, typography } from '../theme'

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
        <ul>
          {kommuner.map((kommun) => (
            <li key={kommun.safe_name}>
              {kommun.proper_name}
              {' — '}
              {kommun.in_system ? 'Ansluten' : 'Ej ansluten'}
            </li>
          ))}
        </ul>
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
