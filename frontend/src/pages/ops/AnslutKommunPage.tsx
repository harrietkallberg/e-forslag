import { useId, useMemo, useState, type FormEvent } from 'react'
import {
  apiAdminConfirmKommun,
  apiAdminStageKommun,
  confirmRefusalReason,
  extractFeedPath,
  extractServiceId,
  isConnectFormKommun,
  type ConfirmRefusalReason,
  type ConnectKommunResult,
  type OpsMunicipality,
  type TroskelEstimate,
  type TroskelEstimateReason,
} from '../../lib/adminApi'
import { useTheme } from '../../hooks/useTheme.tsx'
import { getColors, spacing } from '../../theme'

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

/** "3 omappade" — hur många av kommunens råetiketter som döljer sina Förslag. */
function formatUnmapped(count: number): string {
  return count === 1 ? '1 omappad' : `${count} omappade`
}

/**
 * En rad i kommunlistan.
 *
 * Bekräftelsen nås härifrån och inte bara från staging-svaret: en staging
 * lever i fjorton dagar och bekräftas ofta i en senare session, så ett
 * bekräftelsesteg som bara finns i formulärets lyckade svar är oåtkomligt så
 * snart fliken stängs — vilket gör hela fönstret meningslöst.
 *
 * En Ansluten kommun visar hur många råetiketter som är omappade; själva
 * mappningen görs på undersidan Beslutsmappning.
 */
function KommunListItem({
  kommun,
  staging,
  refusal,
  isConfirmOpen,
  onToggleConfirm,
  onConfirmed,
  onStagingEnded,
}: {
  kommun: OpsMunicipality
  /** Vad staging svarade i den här sessionen, om den gjorde det. */
  staging: ConnectKommunResult | null
  refusal: string | null
  isConfirmOpen: boolean
  onToggleConfirm: () => void
  onConfirmed: (updated: OpsMunicipality) => void
  onStagingEnded: (safeName: string, message: string) => void
}) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const staged = isStaged(kommun)
  const confirmable = isConfirmable(kommun)
  const unmapped = kommun.unmapped_label_count ?? 0

  return (
    <li>
      {kommun.proper_name}
      {kommun.in_system ? ' — Ansluten' : staged ? ' — Staged' : ' — Ej ansluten'}
      {kommun.in_system && unmapped > 0 ? ` — ${formatUnmapped(unmapped)}` : ''}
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
 * Anslut kommun-undersidan: staging, bekräftelse och kommunlistan, som förut.
 *
 * Vad staging svarade (`stagings`) och avvisade bekräftelser (`refusals`) ägs
 * av ops-skalet, inte av den här sidan: estimatet finns bara i staging-svaret,
 * och det ska finnas kvar om operatören går till en annan undersida och
 * tillbaka innan hen bekräftar.
 */
export default function AnslutKommunPage({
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
  const [confirmingSafeName, setConfirmingSafeName] = useState<string | null>(null)

  function closeConfirm(safeName: string) {
    setConfirmingSafeName((current) => (current === safeName ? null : current))
  }

  function handleConfirmed(updated: OpsMunicipality) {
    closeConfirm(updated.safe_name)
    onConfirmed(updated)
  }

  function handleStagingEnded(safeName: string, message: string) {
    closeConfirm(safeName)
    onStagingEnded(safeName, message)
  }

  return (
    <>
      <ConnectKommunPanel
        kommuner={kommuner}
        stagings={stagings}
        refusals={refusals}
        onStaged={onStaged}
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
            refusal={refusals[kommun.safe_name] ?? null}
            isConfirmOpen={confirmingSafeName === kommun.safe_name}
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
    </>
  )
}
