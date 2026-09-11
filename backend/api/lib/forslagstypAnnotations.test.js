import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  createMemoryForslagstypAnnotationStore,
  FORSLAGSTYP_QUEUE_SEED,
  forslagstypStateDraw,
  getNextForslagstypAnnotation,
  submitForslagstypAnnotation,
  undoForslagstypAnnotation,
} from './forslagstypAnnotations.js'
import {
  getNextAmneAnnotation,
  createMemoryAmneAnnotationStore,
  stateDraw as amneStateDraw,
} from './amneAnnotations.js'
import { queueKey } from './blindAnnotation.js'

const ADMIN_SECRET = 'correct-secret-32-chars-minimum!'

/** Never a re-check. */
const NEVER = () => 0.99

function uuid(n) {
  return `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`
}

/**
 * A visible Förslag, carrying every field that would unblind the card — the
 * Kommun, Göteborg's label, the Ämne, the raw label, the Status and the
 * Utfall — each with a value the assertions can search the wire for.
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
    raw_decision: 'Hanteras som en fråga, synpunkt eller felanmälan',
    standardized_decision: 'Beslut fattat',
    utfall: 'Genomförs delvis',
    ...overrides,
  }
}

function corpus(count) {
  return Array.from({ length: count }, (_, i) => forslag(i + 1))
}

function deps(store, draw = NEVER) {
  return { adminSecret: ADMIN_SECRET, store, draw }
}

const AUTH = { providedSecret: ADMIN_SECRET }

async function next(store, draw) {
  const result = await getNextForslagstypAnnotation(deps(store, draw), AUTH)
  assert.equal(result.status, 200, JSON.stringify(result.body))
  return result.body
}

function answerFor(card, overrides = {}) {
  return {
    proposal_id: card.proposal_id,
    outcome: 'labelled',
    label: 'Synpunkt',
    unsure: false,
    note: null,
    shown_title: card.title,
    shown_text: card.text,
    ...overrides,
  }
}

async function answer(store, card, overrides = {}, draw = NEVER) {
  const result = await submitForslagstypAnnotation(deps(store, draw), {
    ...AUTH,
    answer: answerFor(card, overrides),
  })
  assert.equal(result.status, 200, JSON.stringify(result.body))
  return result.body
}

describe('the Förslagstyp queue', () => {
  it('serves the same card on every call until it is answered', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(30) })

    const first = await next(store)
    const again = await next(store)

    assert.notEqual(first.card, null)
    assert.deepEqual(again, first)
  })

  it('offers the four Förslagstyper in one fixed order, which is the order of keys 1–4', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(1) })

    const { labels } = await next(store)

    assert.deepEqual(labels, ['E-förslag', 'Synpunkt', 'Felanmälan', 'Fråga'])
  })

  it('has its own fixed order, not the Ämne queue’s', async () => {
    const proposals = corpus(30)
    const forslagstyp = createMemoryForslagstypAnnotationStore({ proposals })
    const amne = createMemoryAmneAnnotationStore({ proposals, labels: ['Trafik'] })

    const forslagstypHead = (await next(forslagstyp)).card.proposal_id
    const amneHead = (await getNextAmneAnnotation(deps(amne), AUTH)).body.card.proposal_id

    assert.notEqual(forslagstypHead, amneHead)
    // Keyed the way Postgres keys it: md5('forslagstyp-v1' || 'falun-2080' || ':' || '42'),
    // computed independently.
    assert.equal(
      queueKey('falun-2080', '42', FORSLAGSTYP_QUEUE_SEED),
      '54eac5897a5bfd17e95a72f26de3c945',
    )
  })

  it('keeps the order across sessions: a fresh store over the same data serves the same head', async () => {
    const one = createMemoryForslagstypAnnotationStore({ proposals: corpus(20) })
    const other = createMemoryForslagstypAnnotationStore({ proposals: corpus(20).reverse() })

    assert.deepEqual((await next(one)).card, (await next(other)).card)
  })

  it('says nothing is left when there is no visible Förslag', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: [] })

    assert.deepEqual(await next(store), {
      card: null,
      labels: ['E-förslag', 'Synpunkt', 'Felanmälan', 'Fråga'],
      progress: { labelled: 0, skipped: 0 },
    })
  })
})

describe('submitting a Förslagstyp answer', () => {
  async function refused(overrides, proposals = corpus(2)) {
    const store = createMemoryForslagstypAnnotationStore({ proposals })
    const { card } = await next(store)
    const result = await submitForslagstypAnnotation(deps(store), {
      ...AUTH,
      answer: answerFor(card, overrides),
    })
    assert.equal(result.status, 400, JSON.stringify(result.body))
    assert.equal(typeof result.body.error, 'string')
    assert.deepEqual(store.rows(), [], 'a refused answer writes nothing')
  }

  it('refuses an Ämne as a label', () => refused({ label: 'Trafik och kommunikationer' }))
  it('refuses a Förslagstyp spelled otherwise', () => refused({ label: 'e-förslag' }))
  it('refuses a labelled answer without a label', () => refused({ label: null }))
  it('refuses a skipped answer that carries a label', () =>
    refused({ outcome: 'skipped', label: 'Fråga' }))
  it('refuses an unknown outcome', () => refused({ outcome: 'maybe' }))
  it('refuses a proposal_id that is not a UUID', () => refused({ proposal_id: 'goteborg-1480' }))
  it('refuses a proposal_id that is not a visible Förslag', () =>
    refused({ proposal_id: uuid(999) }))

  it('accepts each of the four Förslagstyper', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(5) })
    let state = await next(store)

    for (const label of ['E-förslag', 'Synpunkt', 'Felanmälan', 'Fråga']) {
      state = await answer(store, state.card, { label })
    }

    assert.deepEqual(
      store.rows().map((row) => row.label),
      ['E-förslag', 'Synpunkt', 'Felanmälan', 'Fråga'],
    )
    assert.deepEqual(state.progress, { labelled: 4, skipped: 0 })
  })

  it('stores what the card showed, unsure and the note, and resolves the Förslag server-side', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(2) })
    const { card } = await next(store)

    await answer(store, card, {
      label: 'Felanmälan',
      unsure: true,
      note: '  gatlampa trasig  ',
      shown_title: 'Titeln som visades',
      shown_text: 'Texten som visades.',
    })

    const served = corpus(2).find((p) => p.id === card.proposal_id)
    assert.deepEqual(store.rows(), [
      {
        id: 1,
        municipality_safe_name: served.municipality_safe_name,
        matter_id: served.matter_id,
        outcome: 'labelled',
        label: 'Felanmälan',
        unsure: true,
        note: 'gatlampa trasig',
        is_recheck: false,
        shown_title: 'Titeln som visades',
        shown_text: 'Texten som visades.',
      },
    ])
  })

  it('stores a skip with no label, never counts it as one, and does not serve it again', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(2) })
    const first = await next(store)

    const after = await answer(store, first.card, { outcome: 'skipped', label: undefined })

    assert.equal(store.rows()[0].outcome, 'skipped')
    assert.equal(store.rows()[0].label, null)
    assert.deepEqual(after.progress, { labelled: 0, skipped: 1 })
    assert.notEqual(after.card.proposal_id, first.card.proposal_id)
    const last = await answer(store, after.card)
    assert.equal(last.card, null)
  })

  it('writes nothing without the secret', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(2) })
    const { card } = await next(store)

    const result = await submitForslagstypAnnotation(deps(store), {
      providedSecret: 'wrong',
      answer: answerFor(card),
    })

    assert.equal(result.status, 401)
    assert.deepEqual(store.rows(), [])
  })
})

describe('undoing a Förslagstyp answer', () => {
  it('removes only the most recent answer, and serves that Förslag again', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(5) })
    let state = await next(store)
    const served = []
    for (let i = 0; i < 3; i++) {
      served.push(state.card.proposal_id)
      state = await answer(store, state.card)
    }
    const before = store.rows()

    const result = await undoForslagstypAnnotation(deps(store), AUTH)

    assert.equal(result.status, 200)
    assert.deepEqual(store.rows(), before.slice(0, 2))
    assert.equal(result.body.card.proposal_id, served[2])
    assert.deepEqual(result.body.progress, { labelled: 2, skipped: 0 })
  })

  it('undoes a skip too', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(2) })
    const { card } = await next(store)
    await answer(store, card, { outcome: 'skipped', label: null })

    const result = await undoForslagstypAnnotation(deps(store), AUTH)

    assert.equal(result.body.card.proposal_id, card.proposal_id)
    assert.deepEqual(result.body.progress, { labelled: 0, skipped: 0 })
  })

  it('refuses when there is nothing to undo', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(2) })

    const result = await undoForslagstypAnnotation(deps(store), AUTH)

    assert.equal(result.status, 409)
  })

  it('undoes nothing without the secret', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(2) })
    const { card } = await next(store)
    await answer(store, card)

    const result = await undoForslagstypAnnotation(deps(store), { providedSecret: null })

    assert.equal(result.status, 401)
    assert.equal(store.rows().length, 1)
  })
})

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

describe('Förslagstyp re-checks', () => {
  it('are served just under the injected rate, only from Förslag answered 50+ answers ago', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(80) })
    const labelled = await labelInOrder(store, 60)
    const eligible = new Set(labelled.slice(0, 10))
    const queueHead = (await next(store)).card.proposal_id

    assert.equal((await next(store, () => 1 / 20)).card.proposal_id, queueHead, 'at the rate: new')
    for (const pick of [0, 0.5, 0.999]) {
      const draws = [1 / 20 - 0.001, pick]
      const state = await next(store, () => draws.shift())
      assert.ok(eligible.has(state.card.proposal_id), `pick ${pick}`)
    }
  })

  it('are not served before anything is 50 answers old', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(60) })
    await labelInOrder(store, 49)
    const queueHead = (await next(store)).card.proposal_id

    assert.equal((await next(store, () => 0)).card.proposal_id, queueHead)
  })

  it('get is_recheck when answered, and the first answer is kept', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(80) })
    await labelInOrder(store, 60)

    const recheck = await next(store, () => 0)
    await answer(store, recheck.card, { label: 'Fråga' })

    const rows = store.rows()
    assert.equal(rows.slice(0, 60).some((row) => row.is_recheck), false)
    const last = rows.at(-1)
    assert.equal(last.is_recheck, true)
    const both = rows.filter((row) => row.matter_id === last.matter_id)
    assert.deepEqual(
      both.map((row) => row.label),
      ['Synpunkt', 'Fråga'],
    )
  })

  it('look exactly like a new card on the wire', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(80) })
    await labelInOrder(store, 60)

    const fresh = await next(store)
    const recheck = await next(store, () => 0)

    assert.notEqual(recheck.card.proposal_id, fresh.card.proposal_id)
    assert.deepEqual(Object.keys(recheck), Object.keys(fresh))
    assert.deepEqual(Object.keys(recheck.card), Object.keys(fresh.card))
    assert.deepEqual(recheck.progress, fresh.progress)
    assert.equal(JSON.stringify(recheck).includes('recheck'), false)
  })

  it('are never drawn from a Förslag skipped as a re-check', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(200) })
    await labelInOrder(store, 60)
    const recheck = await next(store, () => 0)
    const skippedId = recheck.card.proposal_id
    await answer(store, recheck.card, { outcome: 'skipped', label: null })
    let state = await next(store)
    for (let i = 0; i < 60; i++) state = await answer(store, state.card)

    for (const pick of [0, 0.2, 0.4, 0.6, 0.8, 0.999]) {
      const draws = [0, pick]
      assert.notEqual((await next(store, () => draws.shift())).card.proposal_id, skippedId)
    }
  })

  it('come from the queue’s own draw: about one in twenty, not in step with the Ämne queue', () => {
    const states = 2000
    const own = []
    const amne = []
    for (let answered = 0; answered < states; answered++) {
      if (forslagstypStateDraw(answered, 'roll') < 1 / 20) own.push(answered)
      if (amneStateDraw(answered, 'roll') < 1 / 20) amne.push(answered)
    }

    assert.ok(own.length > 60 && own.length < 140, `${own.length} re-checks in ${states}`)
    const shared = own.filter((answered) => amne.includes(answered))
    assert.ok(shared.length < own.length / 3, `${shared.length} of ${own.length} in step`)
    assert.equal(forslagstypStateDraw(123, 'roll'), forslagstypStateDraw(123, 'roll'))
  })

  it('serve the same card on every GET at a re-check state, and undo brings it back', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(200) })
    let state = await next(store)
    let answered = 0
    while (answered <= 50 || forslagstypStateDraw(answered, 'roll') >= 1 / 20) {
      state = await answer(store, state.card)
      answered++
      assert.ok(answered < 190, 'no re-check state within the corpus')
    }
    const queueHead = (await next(store)).card

    const reloads = []
    for (let i = 0; i < 4; i++) {
      const result = await getNextForslagstypAnnotation({ adminSecret: ADMIN_SECRET, store }, AUTH)
      reloads.push(result.body.card)
    }

    assert.notDeepEqual(reloads[0], queueHead, 'this state draws a re-check')
    for (const card of reloads) assert.deepEqual(card, reloads[0])

    const defaults = { adminSecret: ADMIN_SECRET, store }
    await submitForslagstypAnnotation(defaults, { ...AUTH, answer: answerFor(reloads[0]) })
    const undone = await undoForslagstypAnnotation(defaults, AUTH)
    assert.deepEqual(undone.body.card, reloads[0])
    assert.deepEqual((await getNextForslagstypAnnotation(defaults, AUTH)).body.card, reloads[0])
  })
})

describe('the Förslagstyp card payload', () => {
  it('carries the id, the title and the text, and no Kommun, Ämne, Status or Utfall', async () => {
    const store = createMemoryForslagstypAnnotationStore({ proposals: corpus(80) })
    await labelInOrder(store, 60)

    for (const state of [await next(store), await next(store, () => 0)]) {
      assert.deepEqual(Object.keys(state.card), ['proposal_id', 'title', 'text'])
      const wire = JSON.stringify(state)
      for (const leak of [
        'municipality_safe_name',
        'matter_id',
        'concerns',
        'amne',
        'raw_decision',
        'standardized_decision',
        'utfall',
        'goteborg',
        'matter-',
        'Gäller-etikett',
        'Nuvarande-ämne',
        'Hanteras som',
        'Beslut fattat',
        'Genomförs delvis',
      ]) {
        assert.equal(wire.includes(leak), false, `${leak} reached the wire`)
      }
    }
  })
})
