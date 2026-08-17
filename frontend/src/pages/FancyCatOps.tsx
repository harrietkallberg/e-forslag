import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  apiAdminDecisionWorkspace,
  apiAdminMunicipalities,
  apiAdminUpsertDecisionMapping,
  AVSLUTADE_MAPPING_TARGETS,
  getAdminSecret,
  setAdminSecret,
  type OpsDecisionWorkspace,
  type OpsMunicipality,
} from '../lib/adminApi'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, spacing, typography } from '../theme'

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

  const anslutna = (kommuner ?? []).filter((kommun) => kommun.in_system)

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
          <section aria-labelledby="ops-kommuner-heading">
            <h2 id="ops-kommuner-heading" style={{ fontSize: 18 }}>
              Anslutna kommuner
            </h2>
            <ul>
              {anslutna.map((kommun) => (
                <li key={kommun.safe_name}>
                  <button
                    type="button"
                    onClick={() => loadWorkspace(kommun)}
                    aria-pressed={selectedKommun?.safe_name === kommun.safe_name}
                  >
                    {kommun.proper_name}
                    {kommun.has_unmapped_decisions ? ' — omappade' : ''}
                  </button>
                </li>
              ))}
            </ul>
          </section>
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
