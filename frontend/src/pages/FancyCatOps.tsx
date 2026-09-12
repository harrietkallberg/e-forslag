import {
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type RefObject,
} from 'react'
import {
  apiAdminAmneAnnotationAnswer,
  apiAdminAmneAnnotationNext,
  apiAdminAmneAnnotationUndo,
  apiAdminConfirmKommun,
  apiAdminDecisionWorkspace,
  apiAdminForslagstypAnnotationAnswer,
  apiAdminForslagstypAnnotationNext,
  apiAdminForslagstypAnnotationUndo,
  apiAdminMunicipalities,
  apiAdminStageKommun,
  apiAdminUpsertDecisionMapping,
  AVSLUTADE_MAPPING_TARGETS,
  confirmRefusalReason,
  extractFeedPath,
  extractServiceId,
  getAdminSecret,
  isConnectFormKommun,
  setAdminSecret,
  type BlindAnnotationAnswer,
  type BlindAnnotationState,
  type ConfirmRefusalReason,
  type ConnectKommunResult,
  type OpsDecisionWorkspace,
  type OpsMunicipality,
  type TroskelEstimate,
  type TroskelEstimateReason,
} from '../lib/adminApi'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, spacing, typography } from '../theme'

const CONNECT_EXAMPLE = {
  properName: 'Gävle',
  baseUrl: 'https://sjalvservice.gavle.se/forslag/',
  serviceId: '1274',
}

/**
 * Anslutning sker i två steg (ADR 0010): staging speglar Förslagen och räknar
 * fram ett estimat, bekräftelsen anger Tröskeln och gör kommunen Ansluten.
 */
const CONNECT_STEPS =
  'Anslutning sker i två steg: först sparas feed-URL:erna och kommunens Förslag ' +
  'speglas — kommunen blir staged men når inga besökare. Därefter bekräftar du ' +
  'Tröskeln, och först då blir kommunen Ansluten.'

/**
 * Varför det saknas ett estimat, sagt så att en operatör vet vad hen ska göra.
 *
 * `sync_failed` står inte här. En misslyckad synk erbjuder ingen bekräftelse
 * alls (ADR 0006), så panelen visas aldrig med den orsaken — synkfelet självt
 * är det som sägs i stället, med en uppmaning att staga om. Texten fanns här
 * och kunde inte nås.
 */
const NO_ESTIMATE_TEXT: Record<Exclude<TroskelEstimateReason, 'sync_failed'>, string> = {
  no_history:
    'Inget estimat: kommunen har ännu inga Förslag med avgjort utfall att räkna på. ' +
    'Det är normalt vid en första anslutning — ange Tröskeln själv.',
  no_candidate:
    'Inget estimat: kommunens Förslag ger inget rimligt tröskelvärde att räkna fram. ' +
    'Ange Tröskeln själv.',
}

/**
 * Vad ett avvisat bekräftande betyder, på svenska och som något att göra.
 *
 * Servern namnger sitt avslag (`reason`) och skriver dessutom en engelsk
 * mening. Meningen är för den som läser HTTP-svar; det här är för operatören.
 * De fyra 409:orna är fyra olika lägen, och särskilt *reverted* och
 * *discarded* är varandras motsatser: den ena kommunen är Ansluten igen med
 * sina Förslag i behåll, den andra är borta.
 */
const CONFIRM_REFUSAL_TEXT: Record<ConfirmRefusalReason, string> = {
  not_staged:
    'Kommunen är inte staged längre, så det finns ingen staging att bekräfta. ' +
    'Staga kommunen igen.',
  expired_discarded:
    'Stagingen hann gå ut. Kommunen var inte Ansluten sedan tidigare, så de ' +
    'speglade Förslagen är borttagna. Staga kommunen igen.',
  expired_reverted:
    'Stagingen hann gå ut. Kommunen är Ansluten igen som förut och har kvar sina ' +
    'Förslag — ändringen du stagade blev aldrig av. Staga om kommunen för att ' +
    'göra om den.',
  no_mirror:
    'Stagingen har ingen lyckad synk bakom sig, så kommunen kan inte bli Ansluten. ' +
    'Rätta feeden och staga om kommunen.',
  troskel_missing:
    'Servern fick ingen Tröskel. Ange antalet röster och bekräfta igen.',
  troskel_invalid:
    'Servern avvisade Tröskeln: den måste vara ett helt antal röster över noll.',
}

/**
 * Om avslaget betyder att stagingen är slut, och inte bara att fältet är fel.
 *
 * Det är skillnaden mellan att stanna kvar i formuläret och rätta en siffra,
 * och att formuläret inte längre har något att bekräfta — då hör beskedet
 * hemma på kommunen i listan, och listan behöver laddas om.
 */
function stagingIsOver(reason: ConfirmRefusalReason): boolean {
  return reason !== 'troskel_missing' && reason !== 'troskel_invalid'
}

/** Andelen Förslag estimatet stämmer med — operatörens säkerhetssignal. */
function formatAgreement(estimate: TroskelEstimate): string {
  const share = (estimate.confidence * 100).toLocaleString('sv-SE', {
    maximumFractionDigits: 1,
  })
  return `${estimate.agreed} av ${estimate.considered} Förslag (${share} %)`
}

/**
 * Vad som händer om stagingen får gå ut — vilket inte är samma sak för alla
 * kommuner (ADR 0010). En kommun som redan var Ansluten återgår med sina
 * Förslag i behåll; en som aldrig varit det töms. Raden säger vilket, så att
 * operatören vet vad en glömd staging kostar innan den kostar det.
 */
function formatExpiryOutcome(kommun: OpsMunicipality): string {
  return kommun.staged_prior_in_system
    ? 'kommunen återgår då till Ansluten med sina Förslag'
    : 'de speglade Förslagen tas då bort'
}

/** Stagingens ålder — CONTEXT.md kräver att den syns för operatören. */
function formatStagingAge(hours: number | null): string {
  if (hours === null) return 'okänd tid'
  if (hours < 48) return hours === 1 ? '1 timme' : `${hours} timmar`
  const days = Math.floor(hours / 24)
  return days === 1 ? '1 dygn' : `${days} dygn`
}

function formatExpiry(expiresAt: string | null): string {
  if (!expiresAt) return 'okänt datum'
  const date = new Date(expiresAt)
  return Number.isNaN(date.getTime()) ? expiresAt : date.toLocaleDateString('sv-SE')
}

/** En öppen staging, oavsett om kommunen redan är Ansluten. */
function isStaged(kommun: OpsMunicipality): boolean {
  return kommun.staged_at !== null
}

/**
 * Om en bekräftelse alls kan lyckas.
 *
 * `confirmKommun` avvisar en staging utan lyckad synk med 409 — ADR 0006
 * låter inte en trasig spegling publicera en kommun — och att erbjuda en
 * knapp som inte kan lyckas är sämre än att inte erbjuda den.
 */
function isConfirmable(kommun: OpsMunicipality): boolean {
  return isStaged(kommun) && kommun.staged_synced_at !== null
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

/**
 * Estimatet staging räknade fram, eller varför det inte finns något.
 *
 * Det här är den enda platsen estimatet beskrivs, och den sitter *inuti*
 * bekräftelseformuläret — inte bredvid det. Förr fanns beskrivningen i två
 * exemplar: panelen visades bara efter en staging i samma session, medan
 * formuläret hade en egen, kortare variant. En bekräftelse från listan med ett
 * estimat i sessionen visade därför andelen men aldrig ADR 0010:s besked om
 * att kommunen troligen *ändrat* sin Tröskel — vilket är hela poängen med en
 * svag andel.
 *
 * Ett svagt estimat betyder oftast att kommunen ändrat sin Tröskel under
 * perioden — inte att estimatet är fel. Det är skillnaden mellan "läs
 * kommunens egen sida" och "lita inte på siffran".
 */
function TroskelEstimatePanel({
  estimate,
  reason,
}: {
  estimate: TroskelEstimate | null
  reason: TroskelEstimateReason | null
}) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)

  if (!estimate) {
    // `sync_failed` når aldrig hit: då erbjuds ingen bekräftelse alls.
    if (!reason || reason === 'sync_failed') return null
    return <p>{NO_ESTIMATE_TEXT[reason]}</p>
  }
  return (
    <>
      <p>
        Mitt Förslags estimat: <strong>{estimate.troskel} röster</strong>. Stämmer med{' '}
        {formatAgreement(estimate)}.
      </p>
      {estimate.likely_changed ? (
        <p style={{ color: colors.textMuted }}>
          Kommunen har troligen ändrat sin Tröskel under perioden — läs kommunens egen
          sida innan du bekräftar.
        </p>
      ) : null}
    </>
  )
}

/**
 * Att bekräfta *är* att operatören anger Tröskeln, så fältet är obligatoriskt
 * och förifylls med estimatet i stället för att lämnas tomt — ADR 0010:s
 * "godkänner eller ändrar" är ett val, inte en inmatning från noll.
 *
 * Estimatet finns bara i det svar staging gav. En bekräftelse i en senare
 * session har därför inget att förifylla med utom kommunens tidigare
 * *bekräftade* Tröskel; ett `voting_threshold` som ingen bekräftat förifylls
 * aldrig, eftersom CONTEXT.md förbjuder att visa en gissning som om kommunen
 * hade sagt den.
 */
function ConfirmKommunForm({
  kommun,
  estimate,
  estimateReason,
  onConfirmed,
  onStagingEnded,
}: {
  kommun: OpsMunicipality
  estimate: TroskelEstimate | null
  estimateReason: TroskelEstimateReason | null
  onConfirmed: (updated: OpsMunicipality) => void
  onStagingEnded: (safeName: string, message: string) => void
}) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const previouslyConfirmed = kommun.voting_threshold_manually_verified
    ? kommun.voting_threshold
    : null
  const [troskel, setTroskel] = useState(
    String(estimate?.troskel ?? previouslyConfirmed ?? ''),
  )
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  // Samma kommun kan ha två bekräftelser på skärmen samtidigt — en i
  // staging-svaret och en i listraden — och två fält med samma id gör
  // etiketten tvetydig för både skärmläsare och tester.
  const fieldId = `confirm-troskel-${kommun.safe_name}-${useId()}`

  async function confirm(event: FormEvent) {
    event.preventDefault()
    const entered = troskel.trim()
    if (entered === '') {
      setError('Ange en Tröskel — att bekräfta är att du anger antalet röster.')
      return
    }
    const parsed = Number(entered)
    if (!Number.isInteger(parsed) || parsed <= 0) {
      setError('Tröskeln måste vara ett helt antal röster över noll.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      onConfirmed(await apiAdminConfirmKommun(kommun.safe_name, parsed))
    } catch (err) {
      const refusal = confirmRefusalReason(err)
      if (refusal && stagingIsOver(refusal)) {
        // Stagingen är slut, så det här formuläret har inget kvar att
        // bekräfta. Beskedet lämnas till sidan, som visar det på kommunen och
        // laddar om listan — annars fortsätter en inaktuell rad att erbjuda
        // en bekräftelse som inte kan lyckas.
        onStagingEnded(kommun.safe_name, CONFIRM_REFUSAL_TEXT[refusal])
        return
      }
      // Kvar i formuläret: servern avvisade siffran, inte stagingen. Klientens
      // egen kontroll gör det nästan onåbart, men "nästan" är inte "aldrig" —
      // en kapplöpning mot en server med en annan uppfattning ska inte visa
      // engelsk rådata.
      setError(
        refusal
          ? CONFIRM_REFUSAL_TEXT[refusal]
          : err instanceof Error
            ? err.message
            : 'Kunde inte bekräfta',
      )
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={confirm} style={{ marginTop: spacing.sm }}>
      <TroskelEstimatePanel estimate={estimate} reason={estimateReason} />
      <label htmlFor={fieldId}>Tröskel (antal röster)</label>
      <input
        id={fieldId}
        inputMode="numeric"
        value={troskel}
        onChange={(event) => setTroskel(event.target.value)}
        style={{ display: 'block', marginTop: spacing.sm, marginBottom: spacing.sm }}
      />
      {estimate ? (
        <p style={{ color: colors.textMuted }}>
          Förifyllt med vårt estimat. Godkänn det eller skriv kommunens egen siffra.
        </p>
      ) : previouslyConfirmed !== null ? (
        <p style={{ color: colors.textMuted }}>
          Förifyllt med kommunens tidigare bekräftade Tröskel.
        </p>
      ) : (
        <p style={{ color: colors.textMuted }}>
          Estimatet räknas fram när kommunen stagas. Ange Tröskeln själv, eller staga om
          kommunen för att få ett nytt estimat.
        </p>
      )}
      <button type="submit" disabled={saving}>
        {saving ? 'Bekräftar…' : 'Bekräfta och anslut'}
      </button>
      {error ? <p style={{ color: colors.errorText }}>{error}</p> : null}
    </form>
  )
}

/**
 * Staging-formuläret för en kommun. Det remontas via `key` när operatören
 * byter kommun, så fälten fylls från raden en gång i stället för att
 * nollställas varje gång listan uppdateras — vilket förr torkade bort
 * synksvaret i samma ögonblick som det kom.
 */
function ConnectKommunForm({
  kommun,
  result,
  refusal,
  onStaged,
  onConfirmed,
  onStagingEnded,
}: {
  kommun: OpsMunicipality
  result: ConnectKommunResult | null
  refusal: string | null
  onStaged: (staged: ConnectKommunResult) => void
  onConfirmed: (updated: OpsMunicipality) => void
  onStagingEnded: (safeName: string, message: string) => void
}) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const [baseUrl, setBaseUrl] = useState(kommun.base_url ?? '')
  const [serviceId, setServiceId] = useState(() => extractServiceId(kommun))
  const [activeFeedPath, setActiveFeedPath] = useState(() =>
    extractFeedPath(kommun.active_url, kommun.base_url, 'activedata'),
  )
  const [archivedFeedPath, setArchivedFeedPath] = useState(() =>
    extractFeedPath(kommun.archived_url, kommun.base_url, 'archiveddata'),
  )
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  async function stage(event: FormEvent) {
    event.preventDefault()
    setLoading(true)
    setError(null)
    try {
      // Ingen Tröskel i kroppen: siffran hör till bekräftelsen, där en
      // människa anger den.
      onStaged(
        await apiAdminStageKommun(kommun.safe_name, {
          base_url: baseUrl.trim(),
          service_id: serviceId.trim(),
          active_feed_path: activeFeedPath.trim(),
          archived_feed_path: archivedFeedPath.trim(),
        }),
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kunde inte staga kommunen')
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <form onSubmit={stage}>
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

        <button type="submit" disabled={loading}>
          {loading ? 'Stagar…' : 'Spara och staga'}
        </button>
      </form>

      {error ? <p style={{ color: colors.errorText }}>{error}</p> : null}
      {refusal ? <p style={{ color: colors.errorText }}>{refusal}</p> : null}
      {result?.sync_error ? (
        <p style={{ color: colors.errorText }}>
          Synken misslyckades: {result.sync_error}. URL:erna är sparade — rätta feeden
          och staga om. Kommunen kan inte bekräftas förrän en synk lyckats.
        </p>
      ) : null}
      {result && !result.sync_error ? (
        <>
          <p style={{ color: colors.accentGreen }}>
            Synken lyckades. {result.proper_name} är staged — bekräfta Tröskeln för att
            ansluta kommunen.
          </p>
          <ConfirmKommunForm
            kommun={result}
            estimate={result.troskel_estimate}
            estimateReason={result.troskel_estimate_reason}
            onConfirmed={onConfirmed}
            onStagingEnded={onStagingEnded}
          />
        </>
      ) : null}
    </>
  )
}

function ConnectKommunPanel({
  kommuner,
  stagings,
  refusals,
  onStaged,
  onConfirmed,
  onStagingEnded,
}: {
  kommuner: OpsMunicipality[]
  stagings: Record<string, ConnectKommunResult>
  refusals: Record<string, string>
  onStaged: (staged: ConnectKommunResult) => void
  onConfirmed: (updated: OpsMunicipality) => void
  onStagingEnded: (safeName: string, message: string) => void
}) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const connectable = useMemo(
    () => kommuner.filter(isConnectFormKommun).sort((a, b) => a.proper_name.localeCompare(b.proper_name, 'sv')),
    [kommuner],
  )
  const [selectedSafeName, setSelectedSafeName] = useState(connectable[0]?.safe_name ?? '')
  const selected = connectable.find((k) => k.safe_name === selectedSafeName) ?? null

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
      <p style={{ marginBottom: spacing.md, color: colors.textMuted }}>{CONNECT_STEPS}</p>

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

      {selected ? (
        <ConnectKommunForm
          key={selected.safe_name}
          kommun={selected}
          result={stagings[selected.safe_name] ?? null}
          refusal={refusals[selected.safe_name] ?? null}
          onStaged={onStaged}
          onConfirmed={onConfirmed}
          onStagingEnded={onStagingEnded}
        />
      ) : null}
    </section>
  )
}

/**
 * En rad i kommunlistan.
 *
 * Bekräftelsen nås härifrån och inte bara från staging-svaret: en staging
 * lever i fjorton dagar och bekräftas ofta i en senare session, så ett
 * bekräftelsesteg som bara finns i formulärets lyckade svar är oåtkomligt så
 * snart fliken stängs — vilket gör hela fönstret meningslöst.
 */
function KommunListItem({
  kommun,
  staging,
  refusal,
  isSelected,
  isConfirmOpen,
  onSelect,
  onToggleConfirm,
  onConfirmed,
  onStagingEnded,
}: {
  kommun: OpsMunicipality
  /** Vad staging svarade i den här sessionen, om den gjorde det. */
  staging: ConnectKommunResult | null
  refusal: string | null
  isSelected: boolean
  isConfirmOpen: boolean
  onSelect: () => void
  onToggleConfirm: () => void
  onConfirmed: (updated: OpsMunicipality) => void
  onStagingEnded: (safeName: string, message: string) => void
}) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const staged = isStaged(kommun)
  const confirmable = isConfirmable(kommun)

  return (
    <li>
      {kommun.in_system ? (
        <button type="button" onClick={onSelect} aria-pressed={isSelected}>
          {kommun.proper_name}
          {' — Ansluten'}
          {kommun.has_unmapped_decisions ? ' — omappade' : ''}
        </button>
      ) : (
        <>
          {kommun.proper_name}
          {staged ? ' — Staged' : ' — Ej ansluten'}
        </>
      )}
      {staged ? (
        <span style={{ color: colors.textMuted }}>
          {' — staged sedan '}
          {formatStagingAge(kommun.staging_age_hours)}
          {', upphör '}
          {formatExpiry(kommun.staging_expires_at)}
          {' — '}
          {formatExpiryOutcome(kommun)}
        </span>
      ) : null}
      {staged && !confirmable ? (
        <p style={{ color: colors.errorText }}>
          Senaste synken misslyckades — staga om kommunen innan den kan bekräftas.
        </p>
      ) : null}
      {/* Ett avslag överlever att stagingen försvinner ur raden: annars vore
          beskedet borta i samma ögonblick som listan laddades om. */}
      {refusal ? <p style={{ color: colors.errorText }}>{refusal}</p> : null}
      {confirmable ? (
        <button type="button" onClick={onToggleConfirm} aria-expanded={isConfirmOpen}>
          {isConfirmOpen ? 'Avbryt bekräftelse' : 'Bekräfta Tröskel'}
        </button>
      ) : null}
      {confirmable && isConfirmOpen ? (
        <ConfirmKommunForm
          kommun={kommun}
          estimate={staging?.troskel_estimate ?? null}
          estimateReason={staging?.troskel_estimate_reason ?? null}
          onConfirmed={onConfirmed}
          onStagingEnded={onStagingEnded}
        />
      ) : null}
    </li>
  )
}

/**
 * Siffertangenterna i tangentbordets ordning: tangent nummer n väljer etikett
 * nummer n, i den ordning servern ger etiketterna. Ämne har tio etiketter och
 * tar alla tio, 0 för den tionde.
 */
const DIGIT_KEYS = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '0'] as const

/**
 * Tangenterna 1–4 väljer E-förslag, Synpunkt, Felanmälan och Fråga, i den
 * ordning servern ger dem. Det finns fyra Förslagstyper, så 5–9 och 0 gör
 * ingenting.
 */
const FORSLAGSTYP_KEYS = DIGIT_KEYS.slice(0, 4)

/** En blind annoteringskö: vad den heter, vilka tangenter den tar, och dess tre anrop. */
type AnnotationQueue = {
  modeLabel: string
  heading: string
  keys: readonly string[]
  next: () => Promise<BlindAnnotationState>
  answer: (answer: BlindAnnotationAnswer) => Promise<BlindAnnotationState>
  undo: () => Promise<BlindAnnotationState>
}

type AnnotationMode = 'amne' | 'forslagstyp'

/**
 * Annoteringens två köer. Samma blinda kort, samma svar och samma ångra; bara
 * frågan, tangenterna och ordningen skiljer, och ordningen bestämmer servern.
 */
const ANNOTATION_QUEUES: Record<AnnotationMode, AnnotationQueue> = {
  amne: {
    modeLabel: 'Ämne',
    heading: 'Ämnesannotering',
    keys: DIGIT_KEYS,
    next: () => apiAdminAmneAnnotationNext(),
    answer: (answer) => apiAdminAmneAnnotationAnswer(answer),
    undo: () => apiAdminAmneAnnotationUndo(),
  },
  forslagstyp: {
    modeLabel: 'Förslagstyp',
    heading: 'Förslagstyp',
    keys: FORSLAGSTYP_KEYS,
    next: () => apiAdminForslagstypAnnotationNext(),
    answer: (answer) => apiAdminForslagstypAnnotationAnswer(answer),
    undo: () => apiAdminForslagstypAnnotationUndo(),
  },
}

const ANNOTATION_MODES: readonly AnnotationMode[] = ['amne', 'forslagstyp']

/**
 * Om tangenttrycket skrivs in i ett fält. Då är en siffra text, inte ett val:
 * anteckningen får innehålla siffror, och det får även sidans andra fält, som
 * Tröskeln.
 */
function isTextEntry(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  if (target.isContentEditable) return true
  if (target instanceof HTMLTextAreaElement || target instanceof HTMLSelectElement) return true
  if (target instanceof HTMLInputElement) {
    return !['checkbox', 'radio', 'button', 'submit', 'reset'].includes(target.type)
  }
  return false
}

/**
 * En blind annoteringskö: operatören bedömer ett Förslag i taget, blint.
 *
 * Kortet visar titel och inledande text och inget annat — inte kommunen, inte
 * Göteborgs Gäller-etikett, inte nuvarande Ämne, inte Status eller Utfall — och
 * en omkontroll ser ut precis som ett nytt kort. Framsteget är två räknare och
 * inget mer: ingen jämförelse, ingen andel som stämmer, ingen gissning.
 *
 * Sidan används för hundratals kort i rad, så den är enkel och snabb: ett val
 * skickas direkt, svaret är nästa kort, och siffertangenterna väljer etikett.
 *
 * Siffertangenterna gäller bara när fokus ligger på sidan självt eller inuti
 * annoteringsytan (`scopeRef`). Annars skulle en siffra tryckt med fokus på en
 * knapp i kommunlistan eller mappningsvyn arkivera en etikett på kortet.
 */
function BlindAnnotationQueue({
  queue,
  scopeRef,
}: {
  queue: AnnotationQueue
  scopeRef: RefObject<HTMLElement | null>
}) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const headingId = useId()
  const noteId = useId()
  const [state, setState] = useState<BlindAnnotationState | null>(null)
  const [unsure, setUnsure] = useState(false)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Två snabba tangenttryck får inte bli två svar på samma kort.
  const inFlight = useRef(false)

  useEffect(() => {
    let cancelled = false
    queue
      .next()
      .then((next) => {
        if (!cancelled) setState(next)
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Kunde inte hämta kort')
      })
    return () => {
      cancelled = true
    }
  }, [queue])

  async function run(request: () => Promise<BlindAnnotationState>) {
    if (inFlight.current) return
    inFlight.current = true
    setBusy(true)
    setError(null)
    try {
      setState(await request())
      setUnsure(false)
      setNote('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kunde inte spara svaret')
    } finally {
      inFlight.current = false
      setBusy(false)
    }
  }

  function answer(outcome: 'labelled' | 'skipped', label: string | null) {
    const card = state?.card
    if (!card) return
    void run(() =>
      queue.answer({
        proposal_id: card.proposal_id,
        outcome,
        label,
        unsure,
        note: note.trim() || null,
        shown_title: card.title,
        shown_text: card.text,
      }),
    )
  }

  // Bunden om vid varje rendering, så att den alltid ser aktuellt kort,
  // osäker-rutan och anteckningen. En layout-effekt och inte en vanlig: den
  // körs i samma commit som visar kortet. En vanlig effekt körs först efteråt,
  // och en siffra tryckt i glappet gick till förra renderingens hanterare —
  // ett andra svar på Förslaget som just besvarats, eller inget alls.
  useLayoutEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey) return
      const target = event.target
      const inScope = target instanceof Node && scopeRef.current?.contains(target)
      if (target !== document.body && !inScope) return
      if (isTextEntry(target)) return
      const index = queue.keys.indexOf(event.key)
      const label = index === -1 ? undefined : state?.labels[index]
      if (!label || !state?.card) return
      event.preventDefault()
      answer('labelled', label)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  })

  const answered = state ? state.progress.labelled + state.progress.skipped : 0

  return (
    <section aria-labelledby={headingId}>
      <h3 id={headingId} style={{ fontSize: 16, marginBottom: spacing.md }}>
        {queue.heading}
      </h3>
      {state ? (
        <p style={{ color: colors.textMuted }}>
          Märkta: {state.progress.labelled} · Överhoppade: {state.progress.skipped}
        </p>
      ) : null}
      {!state && !error ? <p>Hämtar kort…</p> : null}
      {state && !state.card ? <p>Inget kvar att annotera.</p> : null}
      {state?.card ? (
        <article aria-label="Förslag att annotera">
          <h4 style={{ fontSize: 16, marginBottom: spacing.sm }}>{state.card.title}</h4>
          <p style={{ marginBottom: spacing.md }}>{state.card.text}</p>
          <div
            role="group"
            aria-label="Etikett"
            style={{ display: 'flex', flexWrap: 'wrap', gap: spacing.sm, marginBottom: spacing.md }}
          >
            {state.labels.map((label, index) => (
              <button
                key={label}
                type="button"
                disabled={busy}
                onClick={() => answer('labelled', label)}
              >
                {queue.keys[index] ? `${queue.keys[index]} ` : ''}
                {label}
              </button>
            ))}
          </div>
          <label style={{ display: 'block', marginBottom: spacing.sm }}>
            <input
              type="checkbox"
              checked={unsure}
              onChange={(event) => setUnsure(event.target.checked)}
            />{' '}
            Osäker
          </label>
          <label htmlFor={noteId}>Anteckning (valfri)</label>
          <textarea
            id={noteId}
            rows={2}
            value={note}
            onChange={(event) => setNote(event.target.value)}
            style={{ display: 'block', width: '100%', marginTop: spacing.sm, marginBottom: spacing.md }}
          />
          <button type="button" disabled={busy} onClick={() => answer('skipped', null)}>
            Hoppa över
          </button>{' '}
        </article>
      ) : null}
      {state ? (
        <button type="button" disabled={busy || answered === 0} onClick={() => void run(queue.undo)}>
          Ångra
        </button>
      ) : null}
      {error ? <p style={{ color: colors.errorText }}>{error}</p> : null}
    </section>
  )
}

/**
 * Annoteringsytan: Ämne- och Förslagstyp-köerna, en i taget, med ett val av
 * läge överst. Båda är blinda på samma sätt och svarar på samma sätt; bara
 * frågan skiljer. Ytan hålls samlad så att Fas B kan flytta den som en helhet
 * till en egen undersida.
 *
 * Ytan öppnar på Förslagstyp. Ämnesannoteringen är pausad (#112), och en yta
 * som öppnade på Ämne hämtade ett Ämne-kort direkt, så en vilsen siffra på
 * sidan skrev ett svar i den pausade kön.
 *
 * Kön monteras om när läget byts (`key`), så ett halvifyllt osäker-kryss
 * eller en anteckning följer aldrig med till ett kort i den andra kön.
 * Siffertangenterna gäller i hela ytan, lägesvalet inräknat: efter ett klick
 * på "Förslagstyp" ligger fokus där, och nästa siffra ska välja etikett.
 */
function AnnotationArea() {
  const [mode, setMode] = useState<AnnotationMode>('forslagstyp')
  const areaRef = useRef<HTMLElement>(null)
  const headingId = useId()

  return (
    <section
      ref={areaRef}
      aria-labelledby={headingId}
      style={{ marginBottom: spacing.xxxl, maxWidth: 720 }}
    >
      <h2 id={headingId} style={{ fontSize: 18, marginBottom: spacing.md }}>
        Annotering
      </h2>
      <div
        role="group"
        aria-label="Kö"
        style={{ display: 'flex', gap: spacing.sm, marginBottom: spacing.md }}
      >
        {ANNOTATION_MODES.map((option) => (
          <button
            key={option}
            type="button"
            aria-pressed={mode === option}
            onClick={() => setMode(option)}
          >
            {ANNOTATION_QUEUES[option].modeLabel}
          </button>
        ))}
      </div>
      <BlindAnnotationQueue key={mode} queue={ANNOTATION_QUEUES[mode]} scopeRef={areaRef} />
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
  // Vad staging svarade, per kommun, i den här sessionen. Estimatet finns bara
  // i det svaret — listan bär det inte — så bekräftelsen kan förifyllas från
  // det så länge fliken är öppen.
  const [stagings, setStagings] = useState<Record<string, ConnectKommunResult>>({})
  // Ett avvisat bekräftande, per kommun: stagingen är slut och formuläret som
  // visade felet är borta, men operatören måste ändå få veta vilket av lägena
  // det var — särskilt om Förslagen togs bort eller behölls.
  const [confirmRefusals, setConfirmRefusals] = useState<Record<string, string>>({})
  const [confirmingSafeName, setConfirmingSafeName] = useState<string | null>(null)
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
    setConfirmingSafeName((current) => (current === safeName ? null : current))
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

  async function refreshKommuner() {
    try {
      setKommuner(await apiAdminMunicipalities())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kunde inte ladda om kommunerna')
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
        <>
          <AnnotationArea />
          <ConnectKommunPanel
            kommuner={kommuner}
            stagings={stagings}
            refusals={confirmRefusals}
            onStaged={handleStaged}
            onConfirmed={handleConfirmed}
            onStagingEnded={handleStagingEnded}
          />
          <h2 style={{ fontSize: 18, marginBottom: spacing.md }}>Kommuner</h2>
          <ul>
            {kommuner.map((kommun) => (
              <KommunListItem
                key={kommun.safe_name}
                kommun={kommun}
                staging={stagings[kommun.safe_name] ?? null}
                refusal={confirmRefusals[kommun.safe_name] ?? null}
                isSelected={selectedKommun?.safe_name === kommun.safe_name}
                isConfirmOpen={confirmingSafeName === kommun.safe_name}
                onSelect={() => loadWorkspace(kommun)}
                onToggleConfirm={() =>
                  setConfirmingSafeName((current) =>
                    current === kommun.safe_name ? null : kommun.safe_name,
                  )
                }
                onConfirmed={handleConfirmed}
                onStagingEnded={handleStagingEnded}
              />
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
