import { useEffect, useId, useMemo, useRef, useState } from 'react'
import {
  apiAdminDecisionWorkspace,
  apiAdminFlaggedDecisionMappings,
  apiAdminPreviewDecisionDrafts,
  apiAdminSaveDecisionDrafts,
  AVSLUTADE_MAPPING_TARGETS,
  isMappingTarget,
  STATUS_ALLOWING_UTFALL,
  UTFALL_TARGETS,
  type OpsDecisionDraft,
  type OpsDecisionLabel,
  type OpsDecisionPreview,
  type OpsDecisionWorkspace,
  type OpsFlaggedMapping,
  type OpsMunicipality,
} from '../../lib/adminApi'
import { useTheme } from '../../hooks/useTheme.tsx'
import { getColors, spacing } from '../../theme'
import { formatUnmapped } from './opsText'

/**
 * Vad operatören har ändrat på en råetikett, innan något sparas. Tom Status
 * betyder att en omappad etikett ännu inte fått någon; tomt Utfall betyder
 * inget Utfall. `flagged` är "behöver nytt värde", och då är anteckningen
 * flaggan — utan den finns inget att göra ett ärende av.
 */
type LabelEdit = {
  status: string
  utfall: string
  flagged: boolean
  note: string
}

function editOf(label: OpsDecisionLabel): LabelEdit {
  return {
    status: label.standardized_decision ?? '',
    utfall: label.utfall ?? '',
    flagged: label.needs_new_value_note !== null,
    note: label.needs_new_value_note ?? '',
  }
}

/**
 * Utkastet en ändring blir, eller null när den inte ändrar något — eller inte
 * kan skickas än, för att en omappad etikett saknar Status.
 *
 * Utkastet anger alltid Utfall och anteckning, null för inget, så att en
 * sparning aldrig lutar sig mot backendens "utelämnat behåller" (Fas A).
 */
function draftOf(label: OpsDecisionLabel, edit: LabelEdit): OpsDecisionDraft | null {
  // Bara en Status ops får mappa till kan skickas: inte det tomma valet på en
  // omappad etikett, och inte ett äldre värde som Röstning pågår.
  if (!isMappingTarget(edit.status)) return null
  const draft: OpsDecisionDraft = {
    raw_decision: label.raw_decision,
    standardized_decision: edit.status,
    utfall:
      edit.status === STATUS_ALLOWING_UTFALL
        ? (UTFALL_TARGETS.find((utfall) => utfall === edit.utfall) ?? null)
        : null,
    needs_new_value_note: edit.flagged ? edit.note.trim() : null,
  }
  const unchanged =
    draft.standardized_decision === label.standardized_decision &&
    draft.utfall === label.utfall &&
    draft.needs_new_value_note === label.needs_new_value_note
  return unchanged ? null : draft
}

/** Varför en ändring inte kan granskas än, eller null när den kan. */
function problemOf(label: OpsDecisionLabel, edit: LabelEdit): string | null {
  if (!edit.flagged) return null
  if (!isMappingTarget(edit.status)) {
    return `Välj närmaste Status för ”${label.raw_decision}” innan du flaggar den.`
  }
  if (edit.note.trim() === '') {
    return `Skriv vad som saknas för ”${label.raw_decision}” — anteckningen är flaggan.`
  }
  return null
}

function formatVotes(votes: number): string {
  return votes.toLocaleString('sv-SE', { maximumFractionDigits: 1 })
}

function formatTroskel(kommun: OpsDecisionWorkspace['kommun']): string {
  if (kommun.troskel === null) return 'Tröskel: ingen angiven'
  // En Tröskel ingen bekräftat är ett estimat och sägs vara det (ADR 0010).
  const confirmed = kommun.troskel_manually_verified ? 'bekräftad' : 'ej bekräftad'
  return `Tröskel: ${formatVotes(kommun.troskel)} röster (${confirmed})`
}

/** Förslagen bakom en etikett, och deras röster mot Tröskeln. */
function formatCounts(label: OpsDecisionLabel): string {
  const parts = [`${label.forslag} Förslag`]
  parts.push(
    label.reached_troskel === null
      ? 'ingen Tröskel att jämföra med'
      : `${label.reached_troskel} nådde Tröskeln`,
  )
  parts.push(
    label.median_votes === null ? 'inga röster' : `median ${formatVotes(label.median_votes)} röster`,
  )
  return parts.join(' · ')
}

function formatMapping(status: string, utfall: string | null): string {
  return utfall ? `${status} + ${utfall}` : status
}

function LabelRow({
  label,
  edit,
  onChange,
}: {
  label: OpsDecisionLabel
  edit: LabelEdit
  onChange: (edit: LabelEdit) => void
}) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const raw = label.raw_decision
  const unmapped = label.standardized_decision === null
  // En äldre rad kan stå på en Status ops inte längre kan välja (Röstning
  // pågår, ADR 0011). Den visas som nuvarande värde, men erbjuds inte som mål.
  const legacy =
    label.standardized_decision !== null &&
    !(AVSLUTADE_MAPPING_TARGETS as readonly string[]).includes(label.standardized_decision)
      ? label.standardized_decision
      : null
  const utfallAllowed = edit.status === STATUS_ALLOWING_UTFALL

  return (
    <tr style={{ verticalAlign: 'top', borderTop: `1px solid ${colors.borderSoft}` }}>
      <th scope="row" style={{ textAlign: 'left', padding: spacing.sm }}>
        {raw}
      </th>
      <td style={{ padding: spacing.sm }}>
        {formatCounts(label)}
        {unmapped ? (
          <div style={{ color: colors.errorText }}>Omappad — Förslagen döljs för besökare</div>
        ) : null}
      </td>
      <td style={{ padding: spacing.sm, color: colors.textMuted }}>
        {label.example_titles.length > 0 ? label.example_titles.join(' · ') : '—'}
      </td>
      <td style={{ padding: spacing.sm }}>
        <select
          aria-label={`Status för ${raw}`}
          value={edit.status}
          onChange={(event) => {
            const status = event.target.value
            // Av Beslut fattat följer Utfallet med bort: det får inte stå
            // bredvid någon annan Status.
            onChange({
              ...edit,
              status,
              utfall: status === STATUS_ALLOWING_UTFALL ? edit.utfall : '',
            })
          }}
        >
          {unmapped ? <option value="">Välj Status…</option> : null}
          {legacy ? <option value={legacy}>{legacy} (nuvarande)</option> : null}
          {AVSLUTADE_MAPPING_TARGETS.map((status) => (
            <option key={status} value={status}>
              {status}
            </option>
          ))}
        </select>
      </td>
      <td style={{ padding: spacing.sm }}>
        <select
          aria-label={`Utfall för ${raw}`}
          value={utfallAllowed ? edit.utfall : ''}
          disabled={!utfallAllowed}
          onChange={(event) => onChange({ ...edit, utfall: event.target.value })}
        >
          <option value="">Inget Utfall</option>
          {UTFALL_TARGETS.map((utfall) => (
            <option key={utfall} value={utfall}>
              {utfall}
            </option>
          ))}
        </select>
      </td>
      <td style={{ padding: spacing.sm }}>
        <input
          type="checkbox"
          aria-label={`Behöver nytt värde för ${raw}`}
          checked={edit.flagged}
          onChange={(event) => onChange({ ...edit, flagged: event.target.checked })}
        />
        {edit.flagged ? (
          <textarea
            aria-label={`Anteckning för ${raw}`}
            rows={2}
            placeholder="Vilket värde saknas, och varför?"
            value={edit.note}
            onChange={(event) => onChange({ ...edit, note: event.target.value })}
            style={{ display: 'block', width: '100%', marginTop: spacing.sm }}
          />
        ) : null}
      </td>
    </tr>
  )
}

/**
 * Vad Granska svarade: hur många Förslag utkasten skulle flytta, innan något
 * sparas. Spara skickar exakt de utkast som granskades.
 */
function PreviewPanel({
  preview,
  saving,
  onSave,
  onCancel,
}: {
  preview: OpsDecisionPreview
  saving: boolean
  onSave: () => void
  onCancel: () => void
}) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const headingId = useId()

  return (
    <section
      aria-labelledby={headingId}
      style={{
        marginTop: spacing.md,
        padding: spacing.md,
        border: `1px solid ${colors.borderAccentSoft}`,
      }}
    >
      <h4 id={headingId} style={{ fontSize: 16, marginBottom: spacing.sm }}>
        Förhandsgranskning
      </h4>
      <p>{preview.changing_label} Förslag byter etikett</p>
      <p style={preview.becoming_hidden > 0 ? { color: colors.errorText } : undefined}>
        {preview.becoming_hidden} döljs för besökare
      </p>
      <p>{preview.becoming_visible} blir synliga</p>
      {preview.aktiva_affected > 0 ? (
        <p style={{ color: colors.accentAmber }}>
          {preview.aktiva_affected} Aktiva påverkas — de slutar vara Aktiva förslag.
        </p>
      ) : (
        <p>Inga Aktiva påverkas</p>
      )}
      <button type="button" disabled={saving} onClick={onSave}>
        {saving ? 'Sparar…' : 'Spara'}
      </button>{' '}
      <button type="button" disabled={saving} onClick={onCancel}>
        Avbryt
      </button>
    </section>
  )
}

/**
 * Arbetsytan för en kommun: varje råetikett med sina Förslag, röster och
 * exempel, och en Status och ett Utfall att välja.
 *
 * Ändringar är utkast här tills operatören trycker Granska. Förhandsgranskningen
 * räknas av backend från de mappningar som gäller nu, så att den visar vad
 * besökarna faktiskt skulle se; Spara skriver alla utkast i en transaktion,
 * eller inga. En ändring efter granskningen gör den inaktuell, så den stängs.
 *
 * Sidan kan aldrig skapa ett värde (ADR 0015). En etikett som inget värde
 * passar mappas till det närmaste och flaggas med en anteckning.
 */
function DecisionWorkspace({
  workspace,
  onSaved,
}: {
  workspace: OpsDecisionWorkspace
  onSaved: (saved: OpsDecisionWorkspace) => void
}) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const headingId = useId()
  const [edits, setEdits] = useState<Record<string, LabelEdit>>({})
  const [preview, setPreview] = useState<OpsDecisionPreview | null>(null)
  const [previewed, setPreviewed] = useState<OpsDecisionDraft[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const safeName = workspace.kommun.safe_name

  const editFor = (label: OpsDecisionLabel) => edits[label.raw_decision] ?? editOf(label)
  const drafts = workspace.labels.flatMap((label) => {
    const draft = draftOf(label, editFor(label))
    return draft ? [draft] : []
  })
  const problems = workspace.labels.flatMap((label) => {
    const problem = problemOf(label, editFor(label))
    return problem ? [problem] : []
  })

  function change(label: OpsDecisionLabel, edit: LabelEdit) {
    setEdits((current) => ({ ...current, [label.raw_decision]: edit }))
    setPreview(null)
    setNotice(null)
  }

  async function review() {
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const sent = drafts
      setPreview(await apiAdminPreviewDecisionDrafts(safeName, sent))
      setPreviewed(sent)
    } catch (err) {
      setError(`Kunde inte granska: ${err instanceof Error ? err.message : 'okänt fel'}`)
    } finally {
      setBusy(false)
    }
  }

  async function save() {
    setBusy(true)
    setError(null)
    try {
      const saved = await apiAdminSaveDecisionDrafts(safeName, previewed)
      setEdits({})
      setPreview(null)
      setNotice(`Sparat: ${previewed.length} ${previewed.length === 1 ? 'ändring' : 'ändringar'}.`)
      onSaved(saved)
    } catch (err) {
      // Allt eller inget: ett avslag betyder att ingen av ändringarna skrevs,
      // och utkasten finns kvar att rätta.
      setPreview(null)
      setError(`Inget sparades: ${err instanceof Error ? err.message : 'okänt fel'}`)
    } finally {
      setBusy(false)
    }
  }

  function discard() {
    setEdits({})
    setPreview(null)
    setError(null)
  }

  return (
    <section aria-labelledby={headingId} style={{ marginTop: spacing.lg }}>
      <h3 id={headingId} style={{ fontSize: 16, marginBottom: spacing.sm }}>
        Beslutsmappning — {workspace.kommun.proper_name}
      </h3>
      <p style={{ marginBottom: spacing.md }}>{formatTroskel(workspace.kommun)}</p>
      {workspace.labels.length === 0 ? (
        <p>Inga råetiketter att mappa för den här kommunen.</p>
      ) : (
        <div style={{ overflowX: 'auto' }}>
          <table style={{ borderCollapse: 'collapse', width: '100%' }}>
            <thead>
              <tr style={{ textAlign: 'left' }}>
                <th scope="col" style={{ padding: spacing.sm }}>Råetikett</th>
                <th scope="col" style={{ padding: spacing.sm }}>Förslag och röster</th>
                <th scope="col" style={{ padding: spacing.sm }}>Exempel</th>
                <th scope="col" style={{ padding: spacing.sm }}>Status</th>
                <th scope="col" style={{ padding: spacing.sm }}>Utfall</th>
                <th scope="col" style={{ padding: spacing.sm }}>Behöver nytt värde</th>
              </tr>
            </thead>
            <tbody>
              {workspace.labels.map((label) => (
                <LabelRow
                  key={label.raw_decision}
                  label={label}
                  edit={editFor(label)}
                  onChange={(edit) => change(label, edit)}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
      {problems.map((problem) => (
        <p key={problem} style={{ color: colors.errorText }}>
          {problem}
        </p>
      ))}
      <div style={{ marginTop: spacing.md }}>
        <button
          type="button"
          disabled={busy || drafts.length === 0 || problems.length > 0}
          onClick={() => void review()}
        >
          {drafts.length === 0
            ? 'Granska'
            : `Granska ${drafts.length} ${drafts.length === 1 ? 'ändring' : 'ändringar'}`}
        </button>{' '}
        <button type="button" disabled={busy || Object.keys(edits).length === 0} onClick={discard}>
          Släng utkasten
        </button>
      </div>
      {preview ? (
        <PreviewPanel
          preview={preview}
          saving={busy}
          onSave={() => void save()}
          onCancel={() => setPreview(null)}
        />
      ) : null}
      {notice ? <p style={{ color: colors.accentGreen }}>{notice}</p> : null}
      {error ? <p style={{ color: colors.errorText }}>{error}</p> : null}
    </section>
  )
}

/**
 * Etiketterna som flaggats "behöver nytt värde", i alla kommuner. Var och en
 * ska bli ett ärende: ett nytt värde kommer genom ett produktbeslut, med en
 * migrering och en färg, aldrig härifrån (ADR 0015).
 */
function FlaggedLabels({ version }: { version: number }) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const headingId = useId()
  const [flagged, setFlagged] = useState<OpsFlaggedMapping[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    apiAdminFlaggedDecisionMappings()
      .then((body) => {
        if (!cancelled) setFlagged(body.flagged)
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Kunde inte ladda flaggorna')
      })
    return () => {
      cancelled = true
    }
  }, [version])

  return (
    <section aria-labelledby={headingId} style={{ marginTop: spacing.xxxl }}>
      <h3 id={headingId} style={{ fontSize: 16, marginBottom: spacing.sm }}>
        Behöver nytt värde
      </h3>
      <p style={{ color: colors.textMuted, marginBottom: spacing.sm }}>
        Etiketter som inget befintligt värde passar, mappade till det närmaste. Var och en
        ska bli ett ärende — ett nytt värde kommer genom ett produktbeslut, aldrig härifrån.
      </p>
      {flagged === null && !error ? <p>Hämtar…</p> : null}
      {flagged !== null && flagged.length === 0 ? <p>Inga flaggade etiketter.</p> : null}
      {flagged !== null && flagged.length > 0 ? (
        <ul>
          {flagged.map((row) => (
            <li key={`${row.municipality_safe_name}\0${row.raw_decision}`}>
              {row.proper_name} · ”{row.raw_decision}” →{' '}
              {formatMapping(row.standardized_decision, row.utfall)}: {row.needs_new_value_note}
            </li>
          ))}
        </ul>
      ) : null}
      {error ? <p style={{ color: colors.errorText }}>{error}</p> : null}
    </section>
  )
}

/**
 * Beslutsmappning-undersidan: en kommunväljare som visar hur många omappade
 * råetiketter varje Ansluten kommun har, arbetsytan för den valda kommunen,
 * och listan över flaggade etiketter.
 *
 * Bara Anslutna kommuner finns i väljaren: en kommun som inte är Ansluten når
 * inga besökare, så dess etiketter döljer ännu ingenting.
 */
export default function BeslutsmappningPage({
  kommuner,
  onSaved,
}: {
  kommuner: OpsMunicipality[]
  /** Efter en sparning: räkningarna i väljaren kommer från kommunlistan. */
  onSaved: () => void
}) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const [selected, setSelected] = useState('')
  const [workspace, setWorkspace] = useState<OpsDecisionWorkspace | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [flaggedVersion, setFlaggedVersion] = useState(0)
  // Det senaste valet vinner: ett långsamt svar för en kommun operatören redan
  // lämnat får inte hamna under en annan.
  const loadId = useRef(0)
  const selectedRef = useRef('')

  const anslutna = useMemo(
    () =>
      kommuner
        .filter((kommun) => kommun.in_system)
        .sort((a, b) => a.proper_name.localeCompare(b.proper_name, 'sv')),
    [kommuner],
  )

  async function choose(safeName: string) {
    const id = ++loadId.current
    selectedRef.current = safeName
    setSelected(safeName)
    setWorkspace(null)
    setError(null)
    if (!safeName) return
    try {
      const loaded = await apiAdminDecisionWorkspace(safeName)
      if (id === loadId.current) setWorkspace(loaded)
    } catch (err) {
      if (id === loadId.current) {
        setError(`Kunde inte ladda mappningar: ${err instanceof Error ? err.message : 'okänt fel'}`)
      }
    }
  }

  function handleSaved(saved: OpsDecisionWorkspace) {
    if (saved.kommun.safe_name === selectedRef.current) setWorkspace(saved)
    setFlaggedVersion((version) => version + 1)
    onSaved()
  }

  return (
    <section style={{ marginBottom: spacing.xxxl }}>
      <h2 style={{ fontSize: 18, marginBottom: spacing.md }}>Beslutsmappning</h2>
      <p style={{ color: colors.textMuted, marginBottom: spacing.md }}>
        Välj en kommun. Ändringar är utkast tills du granskar dem, och Spara skriver alla på
        en gång — eller inga. En omappad etikett döljer sina Förslag för besökare.
      </p>
      <label htmlFor="decision-kommun">Kommun</label>
      <select
        id="decision-kommun"
        value={selected}
        onChange={(event) => void choose(event.target.value)}
        style={{ display: 'block', marginTop: spacing.sm }}
      >
        <option value="">Välj kommun…</option>
        {anslutna.map((kommun) => {
          const count = kommun.unmapped_label_count ?? 0
          return (
            <option key={kommun.safe_name} value={kommun.safe_name}>
              {kommun.proper_name} — {formatUnmapped(count)}
            </option>
          )
        })}
      </select>
      {error ? <p style={{ color: colors.errorText }}>{error}</p> : null}
      {workspace ? (
        <DecisionWorkspace
          key={workspace.kommun.safe_name}
          workspace={workspace}
          onSaved={handleSaved}
        />
      ) : null}
      <FlaggedLabels version={flaggedVersion} />
    </section>
  )
}
