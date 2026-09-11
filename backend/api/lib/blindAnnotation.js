/**
 * A blind annotation queue: the operator judges Förslag one card at a time,
 * from the title and opening text alone. Ämnesannotering
 * (docs/specs/amne-redesign/phase-0-annotation-page.md) and the Förslagstyp
 * queue (docs/specs/status-and-utfall/README.md, Phase C) are both this
 * queue, and differ only in the seed that fixes their order, the labels an
 * answer may carry, and the table the answers go to.
 *
 * Blind means the card carries a title, an opening text and an opaque id, and
 * nothing else. Not the Kommun — `municipality_safe_name` reads
 * `goteborg-1480`, so the card is identified by `proposals.id` instead — and
 * nothing the Kommun or Mitt Förslag has already said about the Förslag: not
 * Göteborg's Gäller label (`concerns`), not the current Ämne, not a Status or
 * an Utfall. An annotation is the reference those are judged against; a card
 * that showed one would be measuring the operator's agreement with it.
 *
 * A re-check is blind too, and in a stronger sense: nothing tells the client
 * a card is one. It is served through the same builder as a new card, and the
 * server works out that it was a re-check only when the answer arrives.
 *
 * Nothing here writes a Förslag. The store can read Förslag and read, add and
 * remove annotations, and that is all.
 */

import { createHash } from 'node:crypto'
import { authorizeOps } from './opsMunicipalities.js'

/** About one served card in twenty is a re-check. */
export const RECHECK_RATE = 1 / 20

/**
 * A re-check is drawn only from Förslag last answered at least this many
 * answers ago, so the operator's memory of the first answer does not decide
 * the second.
 */
export const RECHECK_MIN_ANSWERS_AGO = 50

/** The cap on an opening text that has no sentence end to stop at. */
export const OPENING_TEXT_MAX_CHARS = 400

export const ANNOTATION_OUTCOMES = Object.freeze(['labelled', 'skipped'])

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const SENTENCE_BOUNDARY = /(?<=[.!?])\s+/

/**
 * The draw behind a queue's re-check decision: a number in [0, 1) derived
 * from the state, never rolled.
 *
 * `purpose` is `'roll'` (re-check or not, against `RECHECK_RATE`) or `'pick'`
 * (which candidate). The state is the number of answers given. A rolled draw
 * made GET /next non-idempotent: the head of the queue never changes on a
 * reload, so a card that changed on reload was a re-check — and the re-check
 * on screen was lost. Derived from the state, the same state serves the same
 * card on every call, and an undo, which restores the previous count, brings
 * back what was shown before it. No server-side memory is needed for either.
 *
 * Keyed on the queue's seed, so two queues at the same answer count do not
 * re-check in lockstep.
 *
 * @param {string} seed
 * @returns {(answerCount: number, purpose: 'roll' | 'pick') => number}
 */
export function stateDrawFor(seed) {
  return (answerCount, purpose) => {
    const hex = createHash('md5').update(`${seed}:${purpose}:${answerCount}`).digest('hex')
    return parseInt(hex.slice(0, 13), 16) / 2 ** 52
  }
}

/**
 * A queue's sort key. Postgres computes the same value as
 * `md5(seed || municipality_safe_name || ':' || matter_id)`, which is what the
 * real store orders by; the memory store orders by this.
 */
export function queueKey(municipalitySafeName, matterId, seed) {
  return createHash('md5').update(`${seed}${municipalitySafeName}:${matterId}`).digest('hex')
}

function cleanText(value) {
  return typeof value === 'string' ? value.replace(/\s+/g, ' ').trim() : ''
}

function capText(text, max = OPENING_TEXT_MAX_CHARS) {
  if (text.length <= max) return text
  const cut = text.slice(0, max)
  const lastSpace = cut.lastIndexOf(' ')
  return `${(lastSpace > max * 0.6 ? cut.slice(0, lastSpace) : cut).trimEnd()}…`
}

/**
 * The first two sentences of `description`, or of `summary` when the
 * description is empty (Göteborg). A sentence ends at `.`, `!` or `?`
 * followed by whitespace. With no sentence end at all the whole text is
 * shown, capped at about 400 characters.
 */
export function openingText(row) {
  const text = cleanText(row.description) || cleanText(row.summary)
  if (!text) return ''
  const sentences = text.split(SENTENCE_BOUNDARY)
  if (sentences.length > 1) return sentences.slice(0, 2).join(' ')
  return capText(text)
}

/**
 * The card, and the whole of it. The three fields are picked out by name
 * rather than the Kommun fields deleted, so a column the store starts
 * selecting tomorrow cannot reach the wire by default.
 */
export function toAnnotationCard(row) {
  return {
    proposal_id: row.id,
    title: cleanText(row.title),
    text: openingText(row),
  }
}

/**
 * Förslag that may be served as a re-check, sorted by id so a draw maps to
 * the same one every time: labelled at some point, never skipped, still
 * visible, and not answered at all in the last `minAnswersAgo` answers.
 *
 * "Not answered at all" rather than "not labelled": a Förslag re-checked five
 * answers ago was labelled five answers ago, whatever its first row says.
 * This is stricter than the spec's "labelled at least 50 answers ago", on
 * purpose.
 *
 * "Never skipped" because a skipped card does not return (spec), and that
 * holds for a skipped re-check too, whatever the earlier label.
 *
 * @param {Array<{ proposal_id: string | null, outcome: string }>} history
 *   every answer, oldest first; `proposal_id` is null for a Förslag no longer
 *   visible, which still counts as an answer given
 */
export function recheckCandidates(history, minAnswersAgo = RECHECK_MIN_ANSWERS_AGO) {
  const lastIndex = new Map()
  const labelled = new Set()
  const skipped = new Set()
  history.forEach((answer, index) => {
    if (!answer.proposal_id) return
    lastIndex.set(answer.proposal_id, index)
    if (answer.outcome === 'labelled') labelled.add(answer.proposal_id)
    if (answer.outcome === 'skipped') skipped.add(answer.proposal_id)
  })
  const newest = history.length - 1
  const out = []
  for (const [proposalId, index] of lastIndex) {
    if (labelled.has(proposalId) && !skipped.has(proposalId) && newest - index >= minAnswersAgo) {
      out.push(proposalId)
    }
  }
  return out.sort()
}

function refuse(error) {
  return { status: 400, body: { error } }
}

/**
 * One blind queue's next / submit / undo, over any store with the surface of
 * `createMemoryAnnotationStore`.
 *
 * @param {{
 *   seed: string,
 *   readLabels: (store: any) => Promise<string[]>,
 *   labelRefusal: string,
 * }} queue
 *   `seed` fixes the order and the re-check draw, and is fixed forever:
 *   changing it reshuffles the queue under an operator who is halfway through
 *   it. `readLabels` reads the vocabulary in the order the card offers it,
 *   which is also the order of the number keys. `labelRefusal` is the error for a label
 *   outside it.
 */
export function createBlindAnnotationQueue({ seed, readLabels, labelRefusal }) {
  const defaultDraw = stateDrawFor(seed)

  function drawOf(deps) {
    return typeof deps.draw === 'function' ? deps.draw : defaultDraw
  }

  async function stateWith(store, row, counted = null) {
    const offered = await readLabels(store)
    const progress = counted ?? (await store.countAnswers())
    return {
      card: row ? toAnnotationCard(row) : null,
      labels: offered,
      progress: { labelled: progress.labelled, skipped: progress.skipped },
    }
  }

  /**
   * The next card: the first Förslag in the fixed order with no answer — or,
   * about one time in twenty, a re-check. Only a new card decides whether the
   * queue is empty; re-checks interleave with the queue and do not outlast it.
   *
   * Both draws are functions of the answer count (`stateDrawFor`), so this is
   * idempotent between answers: a reload cannot tell a re-check from a new
   * card by whether it changes, nor lose one.
   */
  async function nextState(store, draw) {
    let row = await store.nextUnannotated(seed)
    const progress = await store.countAnswers()
    const answered = progress.labelled + progress.skipped
    if (row && draw(answered, 'roll') < RECHECK_RATE) {
      const candidates = recheckCandidates(await store.answerHistory())
      if (candidates.length > 0) {
        const index = Math.min(
          candidates.length - 1,
          Math.floor(draw(answered, 'pick') * candidates.length),
        )
        row = (await store.findVisibleProposalById(candidates[index])) ?? row
      }
    }
    return stateWith(store, row, progress)
  }

  /**
   * @param {{
   *   adminSecret: string | null | undefined,
   *   store: ReturnType<typeof createMemoryAnnotationStore>,
   *   limiter?: { isLimited(clientKey: string): boolean, recordFailure(clientKey: string): void },
   *   draw?: (answerCount: number, purpose: "roll" | "pick") => number,
   * }} deps
   * @param {{ providedSecret: string | null | undefined, clientKey?: string }} input
   */
  async function next(deps, { providedSecret, clientKey }) {
    const denied = authorizeOps(deps, { providedSecret, clientKey })
    if (denied) return denied
    return { status: 200, body: await nextState(deps.store, drawOf(deps)) }
  }

  /**
   * Record one answer and hand back the next card.
   *
   * @param {Parameters<typeof next>[0]} deps
   * @param {{
   *   providedSecret: string | null | undefined,
   *   clientKey?: string,
   *   answer: unknown,
   * }} input
   */
  async function submit(deps, { providedSecret, clientKey, answer }) {
    const denied = authorizeOps(deps, { providedSecret, clientKey })
    if (denied) return denied

    const body = answer && typeof answer === 'object' ? answer : {}
    const { proposal_id: proposalId, outcome, label, unsure, note } = body
    const shownTitle = body.shown_title
    const shownText = body.shown_text

    if (typeof proposalId !== 'string' || !UUID_RE.test(proposalId)) {
      return refuse('Invalid proposal_id')
    }
    if (!ANNOTATION_OUTCOMES.includes(outcome)) {
      return refuse('outcome must be labelled or skipped')
    }
    if (outcome === 'skipped' && label != null) {
      return refuse('A skipped answer carries no label')
    }
    if (outcome === 'labelled') {
      const offered = await readLabels(deps.store)
      if (typeof label !== 'string' || !offered.includes(label)) {
        return refuse(labelRefusal)
      }
    }
    if (unsure !== undefined && typeof unsure !== 'boolean') {
      return refuse('unsure must be a boolean')
    }
    if (note != null && typeof note !== 'string') {
      return refuse('note must be a string')
    }
    if (typeof shownTitle !== 'string' || typeof shownText !== 'string') {
      return refuse('shown_title and shown_text are required')
    }

    const proposal = await deps.store.findVisibleProposalById(proposalId)
    if (!proposal) return refuse('proposal_id is not a visible Förslag')

    const isRecheck = await deps.store.hasLabelledAnswer(
      proposal.municipality_safe_name,
      proposal.matter_id,
    )
    const trimmedNote = typeof note === 'string' ? note.trim() : ''
    await deps.store.insertAnswer({
      municipality_safe_name: proposal.municipality_safe_name,
      matter_id: proposal.matter_id,
      outcome,
      label: outcome === 'labelled' ? label : null,
      unsure: unsure === true,
      note: trimmedNote || null,
      is_recheck: isRecheck,
      shown_title: shownTitle,
      shown_text: shownText,
    })

    return { status: 200, body: await nextState(deps.store, drawOf(deps)) }
  }

  /**
   * Remove the most recent answer — only that one — and serve its Förslag
   * again.
   *
   * The card comes back through the same builder as any other, so an undone
   * re-check is no more recognisable than it was the first time. If the
   * Förslag has since left `proposals_public`, the ordinary next card is
   * served instead.
   *
   * @param {Parameters<typeof next>[0]} deps
   * @param {Parameters<typeof next>[1]} input
   */
  async function undo(deps, { providedSecret, clientKey }) {
    const denied = authorizeOps(deps, { providedSecret, clientKey })
    if (denied) return denied

    const removed = await deps.store.deleteLatestAnswer()
    if (!removed) return { status: 409, body: { error: 'Nothing to undo' } }

    const again = await deps.store.findVisibleProposalByKey(
      removed.municipality_safe_name,
      removed.matter_id,
    )
    if (!again) return { status: 200, body: await nextState(deps.store, drawOf(deps)) }
    return { status: 200, body: await stateWith(deps.store, again) }
  }

  return { next, submit, undo }
}

/**
 * Test double for an annotation store, with exactly the real store's surface.
 * `proposals` stands for `proposals_public`: every row given is visible, and a
 * test that wants a Förslag invisible leaves it out. `labels` stands for a
 * vocabulary table, for a queue that reads its labels from one.
 *
 * @param {{
 *   proposals?: Array<Record<string, any>>,
 *   labels?: string[],
 *   answers?: Array<Record<string, any>>,
 * }} [seed]
 */
export function createMemoryAnnotationStore({ proposals = [], labels = [], answers = [] } = {}) {
  const visible = proposals.map((row) => ({ ...row }))
  const rows = answers.map((row, i) => ({ id: i + 1, ...row }))
  let nextId = rows.length + 1

  const sameKey = (row, municipalitySafeName, matterId) =>
    row.municipality_safe_name === municipalitySafeName && row.matter_id === matterId

  return {
    /** Test hook: every annotation row, oldest first. Not on the real store. */
    rows() {
      return rows.map((row) => ({ ...row }))
    },
    async listLabels() {
      return [...labels]
    },
    async countAnswers() {
      return {
        labelled: rows.filter((row) => row.outcome === 'labelled').length,
        skipped: rows.filter((row) => row.outcome === 'skipped').length,
      }
    },
    async nextUnannotated(seed) {
      const open = visible.filter(
        (p) => !rows.some((row) => sameKey(row, p.municipality_safe_name, p.matter_id)),
      )
      open.sort((a, b) => {
        const ka = queueKey(a.municipality_safe_name, a.matter_id, seed)
        const kb = queueKey(b.municipality_safe_name, b.matter_id, seed)
        return ka < kb ? -1 : ka > kb ? 1 : 0
      })
      return open[0] ? { ...open[0] } : null
    },
    async answerHistory() {
      return rows.map((row) => ({
        proposal_id:
          visible.find((p) => sameKey(p, row.municipality_safe_name, row.matter_id))?.id ?? null,
        outcome: row.outcome,
      }))
    },
    async findVisibleProposalById(id) {
      const found = visible.find((p) => p.id === id)
      return found ? { ...found } : null
    },
    async findVisibleProposalByKey(municipalitySafeName, matterId) {
      const found = visible.find((p) => sameKey(p, municipalitySafeName, matterId))
      return found ? { ...found } : null
    },
    async hasLabelledAnswer(municipalitySafeName, matterId) {
      return rows.some(
        (row) => row.outcome === 'labelled' && sameKey(row, municipalitySafeName, matterId),
      )
    },
    async insertAnswer(row) {
      rows.push({ id: nextId++, ...row })
    },
    async deleteLatestAnswer() {
      const removed = rows.pop()
      return removed
        ? { municipality_safe_name: removed.municipality_safe_name, matter_id: removed.matter_id }
        : null
    },
  }
}
