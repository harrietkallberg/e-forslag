import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  createMemoryAmneAnnotationStore,
  getNextAmneAnnotation,
  openingText,
  OPENING_TEXT_MAX_CHARS,
  orderLabels,
  queueKey,
  QUEUE_SEED,
  RECHECK_MIN_ANSWERS_AGO,
  RECHECK_RATE,
  recheckCandidates,
  stateDraw,
  submitAmneAnnotation,
  toAnnotationCard,
  undoAmneAnnotation,
} from './amneAnnotations.js'

const ADMIN_SECRET = 'correct-secret-32-chars-minimum!'

const LABELS = [
  'Trafik',
  'Övrigt/Annat',
  'Idrott och fritid',
  'Kultur',
  'Miljö',
  'Park och natur',
  'Skola och förskola',
  'Stadsplanering',
  'Omsorg',
  'Belysning',
]

/** Never a re-check. */
const NEVER = () => 0.99

function uuid(n) {
  return `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`
}

/**
 * A visible Förslag, carrying every field that would unblind the card, each
 * with a value the assertions can search the wire for.
 */
function forslag(n, overrides = {}) {
  return {
    id: uuid(n),
    municipality_safe_name: 'goteborg-1480',
    matter_id: `matter-${n}`,
    title: `Förslag ${n}`,
    description: `Beskrivning ${n}. Andra meningen ${n}. Tredje meningen ${n}.`,
    summary: null,
    concerns: 'Gäller-etikett',
    amne: 'Nuvarande-ämne',
    ...overrides,
  }
}

function corpus(count) {
  return Array.from({ length: count }, (_, i) => forslag(i + 1))
}

/** `draw` stands in for `stateDraw`; the tests' draws ignore the state unless they say otherwise. */
function deps(store, draw = NEVER) {
  return { adminSecret: ADMIN_SECRET, store, draw }
}

const AUTH = { providedSecret: ADMIN_SECRET }

async function next(store, draw) {
  const result = await getNextAmneAnnotation(deps(store, draw), AUTH)
  assert.equal(result.status, 200)
  return result.body
}

function answerFor(card, overrides = {}) {
  return {
    proposal_id: card.proposal_id,
    outcome: 'labelled',
    label: 'Trafik',
    unsure: false,
    note: null,
    shown_title: card.title,
    shown_text: card.text,
    ...overrides,
  }
}

async function answer(store, card, overrides = {}, draw = NEVER) {
  const result = await submitAmneAnnotation(deps(store, draw), {
    ...AUTH,
    answer: answerFor(card, overrides),
  })
  assert.equal(result.status, 200, JSON.stringify(result.body))
  return result.body
}

/** Label `count` cards in queue order. Returns the ids in the order labelled. */
async function labelInOrder(store, count) {
  const ids = []
  let state = await next(store)
  for (let i = 0; i < count; i++) {
    ids.push(state.card.proposal_id)
    state = await answer(store, state.card)
  }
  return ids
}

describe('the queue', () => {
  it('serves the same card on every call until it is answered', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(30), labels: LABELS })

    const first = await next(store)
    const again = await next(store)
    const third = await next(store)

    assert.deepEqual(again.card, first.card)
    assert.deepEqual(third.card, first.card)
  })

  it('walks every visible Förslag in one fixed pseudo-random order', async () => {
    const proposals = corpus(30)
    const store = createMemoryAmneAnnotationStore({ proposals, labels: LABELS })

    const served = await labelInOrder(store, proposals.length)

    const expected = [...proposals]
      .sort((a, b) =>
        queueKey(a.municipality_safe_name, a.matter_id).localeCompare(
          queueKey(b.municipality_safe_name, b.matter_id),
        ),
      )
      .map((p) => p.id)
    assert.deepEqual(served, expected)
    // Pseudo-random, not insertion order.
    assert.notDeepEqual(served, proposals.map((p) => p.id))
    assert.equal((await next(store)).card, null)
  })

  it('keeps the order across sessions: a fresh store over the same data agrees', async () => {
    const one = createMemoryAmneAnnotationStore({ proposals: corpus(20), labels: LABELS })
    const other = createMemoryAmneAnnotationStore({
      proposals: corpus(20).reverse(),
      labels: LABELS,
    })

    assert.deepEqual(await labelInOrder(one, 20), await labelInOrder(other, 20))
  })

  it('keys the order on the seed, the safe name and the matter id, the way Postgres md5 does', () => {
    assert.equal(
      queueKey('falun-2080', '42'),
      // md5('amnesannotering-v1' || 'falun-2080' || ':' || '42')
      queueKey('falun-2080', '42', QUEUE_SEED),
    )
    assert.match(queueKey('falun-2080', '42'), /^[0-9a-f]{32}$/)
    assert.notEqual(queueKey('falun-2080', '42'), queueKey('falun-2080', '43'))
  })

  it('does not serve a skipped card again, and never counts a skip as a label', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(3), labels: LABELS })

    const first = await next(store)
    const after = await answer(store, first.card, { outcome: 'skipped', label: null })

    assert.notEqual(after.card.proposal_id, first.card.proposal_id)
    assert.deepEqual(after.progress, { labelled: 0, skipped: 1 })
    const rest = await answer(store, after.card)
    const last = await answer(store, rest.card)
    assert.equal(last.card, null)
    assert.deepEqual(last.progress, { labelled: 2, skipped: 1 })
  })

  it('serves the labels from amnen in one fixed order, Övrigt/Annat included', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(1), labels: LABELS })
    const reversed = createMemoryAmneAnnotationStore({
      proposals: corpus(1),
      labels: [...LABELS].reverse(),
    })

    const { labels } = await next(store)

    assert.equal(labels.length, 10)
    assert.deepEqual(labels, (await next(reversed)).labels)
    assert.ok(labels.includes('Övrigt/Annat'))
    assert.equal(labels.at(-1), 'Övrigt/Annat', 'Swedish order puts Ö last')
    assert.deepEqual(orderLabels(['b', 'Ö', 'a', 'Å']), ['a', 'b', 'Å', 'Ö'])
  })

  it('says nothing is left when every visible Förslag has an answer', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: [], labels: LABELS })

    const state = await next(store)

    assert.deepEqual(state, {
      card: null,
      labels: orderLabels(LABELS),
      progress: { labelled: 0, skipped: 0 },
    })
  })
})

describe('re-checks', () => {
  it('are eligible only once labelled and unanswered for 50+ answers', () => {
    // 60 answers on 60 Förslag, oldest first: the newest is 0 answers ago,
    // the oldest 59.
    const history = Array.from({ length: 60 }, (_, i) => ({
      proposal_id: uuid(i + 1),
      outcome: 'labelled',
    }))

    const eligible = recheckCandidates(history)

    // Index 9 is 50 answers ago; index 10 is 49.
    assert.deepEqual(
      eligible,
      history.slice(0, 10).map((row) => row.proposal_id),
    )
    assert.equal(RECHECK_MIN_ANSWERS_AGO, 50)
  })

  it('are not drawn from a Förslag answered again recently, skipped only, or no longer visible', () => {
    const history = [
      { proposal_id: uuid(1), outcome: 'labelled' }, // re-answered below
      { proposal_id: uuid(2), outcome: 'skipped' }, // never labelled
      { proposal_id: null, outcome: 'labelled' }, // no longer visible
      { proposal_id: uuid(3), outcome: 'labelled' }, // eligible
      ...Array.from({ length: 55 }, (_, i) => ({ proposal_id: uuid(100 + i), outcome: 'labelled' })),
      { proposal_id: uuid(1), outcome: 'labelled' },
    ]

    const eligible = recheckCandidates(history)

    assert.ok(eligible.includes(uuid(3)))
    assert.equal(eligible.includes(uuid(1)), false, 're-answered 0 answers ago')
    assert.equal(eligible.includes(uuid(2)), false, 'skipped, never labelled')
    assert.equal(eligible.includes(null), false, 'no longer visible')
    // The fillers old enough are eligible too; the young ones are not.
    assert.ok(eligible.includes(uuid(100)))
    assert.equal(eligible.includes(uuid(154)), false)
  })

  it('are served at the injected rate, and only when the draw is under it', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(80), labels: LABELS })
    const labelled = await labelInOrder(store, 60)
    const eligible = new Set(labelled.slice(0, 10))
    const queueHead = (await next(store)).card.proposal_id

    // At the rate: a new card.
    const atRate = await next(store, () => RECHECK_RATE)
    assert.equal(atRate.card.proposal_id, queueHead)

    // Just under it: a re-check, from the eligible ten only, whichever index
    // the second draw lands on.
    for (const pick of [0, 0.25, 0.5, 0.999]) {
      const draws = [RECHECK_RATE - 0.001, pick]
      const state = await next(store, () => draws.shift())
      assert.ok(eligible.has(state.card.proposal_id), `pick ${pick}`)
    }
  })

  it('come out at about one in twenty across states, from the default draw', () => {
    let rechecks = 0
    const states = 2000
    for (let answered = 0; answered < states; answered++) {
      const roll = stateDraw(answered, 'roll')
      assert.ok(roll >= 0 && roll < 1)
      if (roll < RECHECK_RATE) rechecks++
    }

    assert.ok(rechecks > states / 20 - 40 && rechecks < states / 20 + 40, `${rechecks} re-checks`)
    // A function of the state, not a roll: asking again gives the same answer.
    assert.equal(stateDraw(123, 'roll'), stateDraw(123, 'roll'))
    assert.notEqual(stateDraw(123, 'roll'), stateDraw(123, 'pick'))
  })

  it('serve the same re-check on every call at a state that draws one, and undo brings it back', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(200), labels: LABELS })
    let state = await next(store)
    let answered = 0
    // Answer new cards until the default draw says "re-check" at a state
    // where a candidate exists (51+ answers).
    while (answered <= RECHECK_MIN_ANSWERS_AGO || stateDraw(answered, 'roll') >= RECHECK_RATE) {
      state = await answer(store, state.card)
      answered++
      assert.ok(answered < 190, 'no re-check state within the corpus')
    }
    const queueHead = (await next(store)).card

    const reloads = []
    for (let i = 0; i < 5; i++) reloads.push((await next(store, stateDraw)).card)

    assert.notDeepEqual(reloads[0], queueHead, 'this state draws a re-check')
    for (const card of reloads) assert.deepEqual(card, reloads[0], 'a reload serves the same card')

    await answer(store, reloads[0], {}, stateDraw)
    const undone = await undoAmneAnnotation(deps(store, stateDraw), AUTH)
    assert.deepEqual(undone.body.card, reloads[0])
    assert.deepEqual((await next(store, stateDraw)).card, reloads[0], 'and so does /next after the undo')
  })

  it('are never drawn from a Förslag that was skipped, even one labelled earlier', () => {
    const history = [
      { proposal_id: uuid(1), outcome: 'labelled' },
      { proposal_id: uuid(1), outcome: 'skipped' }, // a skipped re-check
      { proposal_id: uuid(2), outcome: 'labelled' },
      ...Array.from({ length: 55 }, (_, i) => ({ proposal_id: uuid(100 + i), outcome: 'labelled' })),
    ]

    const eligible = recheckCandidates(history)

    assert.equal(eligible.includes(uuid(1)), false, 'a skipped card does not return')
    assert.ok(eligible.includes(uuid(2)))
    assert.deepEqual(eligible, [...eligible].sort(), 'sorted, so a draw maps to one Förslag')
  })

  it('do not serve a skipped re-check again', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(200), labels: LABELS })
    const labelled = await labelInOrder(store, 60)
    const recheck = await next(store, () => 0)
    const skippedId = recheck.card.proposal_id
    assert.ok(labelled.slice(0, 10).includes(skippedId), 'a re-check was served')
    await answer(store, recheck.card, { outcome: 'skipped', label: null })
    let state = await next(store)
    for (let i = 0; i < 60; i++) state = await answer(store, state.card)

    // Force a re-check at every candidate index: the skipped one is not among them.
    for (const pick of [0, 0.2, 0.4, 0.6, 0.8, 0.999]) {
      const draws = [0, pick]
      const served = await next(store, () => draws.shift())
      assert.notEqual(served.card.proposal_id, skippedId)
    }
  })

  it('are not served before anything is 50 answers old', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(60), labels: LABELS })
    await labelInOrder(store, 49)
    const queueHead = (await next(store)).card.proposal_id

    const state = await next(store, () => 0)

    assert.equal(state.card.proposal_id, queueHead)
  })

  it('look exactly like a new card on the wire', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(80), labels: LABELS })
    await labelInOrder(store, 60)

    const fresh = await next(store)
    const recheck = await next(store, () => 0)

    assert.notEqual(recheck.card.proposal_id, fresh.card.proposal_id)
    assert.deepEqual(Object.keys(recheck), Object.keys(fresh))
    assert.deepEqual(Object.keys(recheck.card), Object.keys(fresh.card))
    assert.deepEqual(recheck.progress, fresh.progress)
    assert.equal(JSON.stringify(recheck).includes('recheck'), false)
  })

  it('get is_recheck when answered, and a first answer does not', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(80), labels: LABELS })
    await labelInOrder(store, 60)

    const recheck = await next(store, () => 0)
    await answer(store, recheck.card, { label: 'Kultur' })

    const rows = store.rows()
    assert.equal(rows.length, 61)
    assert.equal(rows.slice(0, 60).some((row) => row.is_recheck), false)
    const last = rows.at(-1)
    assert.equal(last.is_recheck, true)
    assert.equal(last.label, 'Kultur')
    // The first answer is kept: a re-check adds a row, it never overwrites.
    const earlier = rows.filter(
      (row) => row.matter_id === last.matter_id && row.municipality_safe_name === last.municipality_safe_name,
    )
    assert.equal(earlier.length, 2)
    assert.equal(earlier[0].label, 'Trafik')
  })
})

describe('the card payload', () => {
  it('contains no municipality_safe_name, matter_id, concerns or amne', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(80), labels: LABELS })
    await labelInOrder(store, 60)

    for (const state of [await next(store), await next(store, () => 0)]) {
      assert.deepEqual(Object.keys(state.card), ['proposal_id', 'title', 'text'])
      const wire = JSON.stringify(state)
      for (const leak of [
        'municipality_safe_name',
        'matter_id',
        'concerns',
        'amne',
        'goteborg',
        'matter-',
        'Gäller-etikett',
        'Nuvarande-ämne',
      ]) {
        assert.equal(wire.includes(leak), false, `${leak} reached the wire`)
      }
    }
  })

  it('is built from named fields, so a column the store adds cannot leak', () => {
    const card = toAnnotationCard({ ...forslag(1), send_to: 'Trafiknämnden', votes: 12 })

    assert.deepEqual(card, {
      proposal_id: uuid(1),
      title: 'Förslag 1',
      text: 'Beskrivning 1. Andra meningen 1.',
    })
  })
})

describe('openingText', () => {
  it('is the first two sentences of the description', () => {
    assert.equal(
      openingText({ description: 'Bygg en park! Den behövs? Ja. Verkligen.' }),
      'Bygg en park! Den behövs?',
    )
  })

  it('falls back to the summary when the description is empty (Göteborg)', () => {
    assert.equal(
      openingText({ description: '  ', summary: 'Sammanfattning. Mer text. Ännu mer.' }),
      'Sammanfattning. Mer text.',
    )
    assert.equal(openingText({ description: null, summary: 'Kort.' }), 'Kort.')
  })

  it('splits only where the mark is followed by whitespace, newlines included', () => {
    assert.equal(
      openingText({ description: 'Version 2.0 är bra.\nNästa rad.\n\nTredje.' }),
      'Version 2.0 är bra. Nästa rad.',
    )
  })

  it('shows a text with no sentence end whole, capped at about 400 characters', () => {
    const short = 'ingen punkt här'
    assert.equal(openingText({ description: short }), short)

    const long = 'ord '.repeat(300).trim()
    const shown = openingText({ description: long })
    assert.ok(shown.length <= OPENING_TEXT_MAX_CHARS + 1)
    assert.ok(shown.length > OPENING_TEXT_MAX_CHARS * 0.9)
    assert.ok(shown.endsWith('…'))
  })

  it('is empty when there is no text at all', () => {
    assert.equal(openingText({ description: null, summary: null }), '')
  })
})

describe('submitting an answer', () => {
  async function refused(overrides, proposals = corpus(2)) {
    const store = createMemoryAmneAnnotationStore({ proposals, labels: LABELS })
    const { card } = await next(store)
    const result = await submitAmneAnnotation(deps(store), {
      ...AUTH,
      answer: answerFor(card, overrides),
    })
    assert.equal(result.status, 400, JSON.stringify(result.body))
    assert.equal(typeof result.body.error, 'string')
    assert.deepEqual(store.rows(), [], 'a refused answer writes nothing')
  }

  it('refuses a label that is not one of amnen', () => refused({ label: 'Kategori' }))
  it('refuses a labelled answer without a label', () => refused({ label: null }))
  it('refuses a skipped answer that carries a label', () =>
    refused({ outcome: 'skipped', label: 'Trafik' }))
  it('refuses an unknown outcome', () => refused({ outcome: 'maybe' }))
  it('refuses a proposal_id that is not a UUID', () => refused({ proposal_id: 'goteborg-1480' }))
  it('refuses a proposal_id that is not a visible Förslag', () => refused({ proposal_id: uuid(999) }))
  it('refuses an unsure that is not a boolean', () => refused({ unsure: 'yes' }))
  it('refuses a note that is not a string', () => refused({ note: 42 }))
  it('refuses an answer without the shown text', () => refused({ shown_text: undefined }))

  it('stores what the card showed, unsure and the note, and resolves the Förslag server-side', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(2), labels: LABELS })
    const { card } = await next(store)

    await answer(store, card, {
      label: 'Övrigt/Annat',
      unsure: true,
      note: '  passar ingenstans  ',
      shown_title: 'Titeln som visades',
      shown_text: 'Texten som visades.',
    })

    const [row] = store.rows()
    const served = corpus(2).find((p) => p.id === card.proposal_id)
    assert.deepEqual(row, {
      id: 1,
      municipality_safe_name: served.municipality_safe_name,
      matter_id: served.matter_id,
      outcome: 'labelled',
      label: 'Övrigt/Annat',
      unsure: true,
      note: 'passar ingenstans',
      is_recheck: false,
      shown_title: 'Titeln som visades',
      shown_text: 'Texten som visades.',
    })
  })

  it('stores a skip with no label', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(2), labels: LABELS })
    const { card } = await next(store)

    await answer(store, card, { outcome: 'skipped', label: undefined, note: '' })

    const [row] = store.rows()
    assert.equal(row.outcome, 'skipped')
    assert.equal(row.label, null)
    assert.equal(row.note, null)
  })

  it('rejects a missing secret without writing', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(2), labels: LABELS })
    const { card } = await next(store)

    const result = await submitAmneAnnotation(deps(store), {
      providedSecret: null,
      answer: answerFor(card),
    })

    assert.equal(result.status, 401)
    assert.deepEqual(store.rows(), [])
  })
})

describe('the gate', () => {
  it('serves no card without the secret', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(2), labels: LABELS })

    const result = await getNextAmneAnnotation(deps(store), { providedSecret: 'wrong' })

    assert.equal(result.status, 401)
    assert.equal(JSON.stringify(result.body).includes('Förslag'), false)
  })

  it('throttles repeated wrong secrets like the other ops routes', async () => {
    const failures = []
    const limiter = {
      isLimited: () => failures.length >= 2,
      recordFailure: (key) => failures.push(key),
    }
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(1), labels: LABELS })
    const statuses = []
    for (let i = 0; i < 3; i++) {
      const result = await undoAmneAnnotation(
        { adminSecret: ADMIN_SECRET, store, limiter },
        { providedSecret: 'wrong', clientKey: '10.0.0.1' },
      )
      statuses.push(result.status)
    }
    assert.deepEqual(statuses, [401, 401, 429])
  })
})

describe('undo', () => {
  it('removes only the most recent answer, and serves that Förslag again', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(5), labels: LABELS })
    const labelled = await labelInOrder(store, 3)
    const before = store.rows()

    const result = await undoAmneAnnotation(deps(store), AUTH)

    assert.equal(result.status, 200)
    assert.deepEqual(store.rows(), before.slice(0, 2))
    assert.equal(result.body.card.proposal_id, labelled[2])
    assert.deepEqual(result.body.progress, { labelled: 2, skipped: 0 })
  })

  it('serves an undone re-check again, as a card like any other', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(80), labels: LABELS })
    await labelInOrder(store, 60)
    const recheck = await next(store, () => 0)
    await answer(store, recheck.card)

    const result = await undoAmneAnnotation(deps(store, () => 0), AUTH)

    assert.deepEqual(result.body.card, recheck.card)
    assert.equal(store.rows().length, 60)
    assert.equal(store.rows().some((row) => row.is_recheck), false)
  })

  it('undoes a skip too', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(2), labels: LABELS })
    const { card } = await next(store)
    await answer(store, card, { outcome: 'skipped', label: null })

    const result = await undoAmneAnnotation(deps(store), AUTH)

    assert.equal(result.body.card.proposal_id, card.proposal_id)
    assert.deepEqual(result.body.progress, { labelled: 0, skipped: 0 })
  })

  it('refuses when there is nothing to undo', async () => {
    const store = createMemoryAmneAnnotationStore({ proposals: corpus(2), labels: LABELS })

    const result = await undoAmneAnnotation(deps(store), AUTH)

    assert.equal(result.status, 409)
    assert.deepEqual(store.rows(), [])
  })

  it('serves the ordinary next card when the undone Förslag is no longer visible', async () => {
    const proposals = corpus(3)
    const store = createMemoryAmneAnnotationStore({
      proposals: proposals.slice(1),
      labels: LABELS,
      answers: [
        {
          municipality_safe_name: proposals[0].municipality_safe_name,
          matter_id: proposals[0].matter_id,
          outcome: 'labelled',
          label: 'Trafik',
        },
      ],
    })

    const result = await undoAmneAnnotation(deps(store), AUTH)

    assert.equal(result.status, 200)
    assert.deepEqual(store.rows(), [])
    assert.ok([uuid(2), uuid(3)].includes(result.body.card.proposal_id))
  })
})
