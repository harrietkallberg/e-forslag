import { useEffect, useId, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import {
  apiAdminAmneAnnotationAnswer,
  apiAdminAmneAnnotationNext,
  apiAdminAmneAnnotationUndo,
  apiAdminForslagstypAnnotationAnswer,
  apiAdminForslagstypAnnotationNext,
  apiAdminForslagstypAnnotationUndo,
  type BlindAnnotationAnswer,
  type BlindAnnotationState,
} from '../../lib/adminApi'
import { useTheme } from '../../hooks/useTheme.tsx'
import { getColors, spacing } from '../../theme'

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
 * annoteringsytan (`scopeRef`). Annars skulle en siffra tryckt med fokus på
 * ops-sidans navigering arkivera en etikett på kortet.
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
 * Annotering-undersidan: Ämne- och Förslagstyp-köerna, en i taget, med ett val
 * av läge överst. Båda är blinda på samma sätt och svarar på samma sätt; bara
 * frågan skiljer. Ytan flyttades hit som en helhet när ops-sidan delades i
 * undersidor (Fas B), utan att köernas beteende ändrades.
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
export default function AnnoteringPage() {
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
