import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { createMemoryOpsDecisionStore } from './opsDecisionMappings.js'
import { previewOpsDecisionDrafts } from './opsDecisionPreview.js'

const ADMIN_SECRET = 'correct-secret-32-chars-minimum!'

const FALUN = {
  safe_name: 'falun-2080',
  proper_name: 'Falun',
  voting_threshold: 40,
  voting_threshold_manually_verified: true,
}

/** A Förslag as `proposals_public` shows it: its Status and Utfall. */
const shown = (id, standardized_decision, utfall = null) => ({
  id,
  standardized_decision,
  utfall,
  visible: true,
})

/** A Förslag the view leaves out: it resolves to no Status a visitor may see. */
const hidden = (id) => ({ id, standardized_decision: null, utfall: null, visible: false })

function draft(raw_decision, standardized_decision, utfall = null, needs_new_value_note = null) {
  return { raw_decision, standardized_decision, utfall, needs_new_value_note }
}

/**
 * Falun, and what the database answers for the drafts below: the view before
 * and after they are applied inside a transaction that is rolled back. The
 * rows are worked by hand — which Förslag the view would show, and as what —
 * so every expected count comes from this table, not from the code.
 *
 *   Förslag  label     before                        after
 *   a1, a2   Avslag    Beslut fattat + Genomförs ej  hidden (Avvisat utan publicering)
 *   b1       Beslutad  hidden (unmapped)             Beslut fattat + Genomförs
 *   p1, p2   Pågår     Röstning pågår (Aktiva)       Utredning pågår
 *   u1       Utreds    Utredning pågår               Utredning pågår (flag only)
 *   h1       Avvisad   hidden                        hidden (Ej längre listad)
 *   d1       Delvis    Beslut fattat + Genomförs     Beslut fattat + Genomförs delvis
 *   x1       (none)    Röstning pågår                Röstning pågår
 */
const BEFORE = [
  shown('a1', 'Beslut fattat', 'Genomförs ej'),
  shown('a2', 'Beslut fattat', 'Genomförs ej'),
  hidden('b1'),
  shown('p1', 'Röstning pågår'),
  shown('p2', 'Röstning pågår'),
  shown('u1', 'Utredning pågår'),
  hidden('h1'),
  shown('d1', 'Beslut fattat', 'Genomförs'),
  shown('x1', 'Röstning pågår'),
]
const AFTER = [
  hidden('a1'),
  hidden('a2'),
  shown('b1', 'Beslut fattat', 'Genomförs'),
  shown('p1', 'Utredning pågår'),
  shown('p2', 'Utredning pågår'),
  shown('u1', 'Utredning pågår'),
  hidden('h1'),
  shown('d1', 'Beslut fattat', 'Genomförs delvis'),
  shown('x1', 'Röstning pågår'),
]

const DRAFTS = [
  draft('Avslag', 'Avvisat utan publicering'),
  draft('Beslutad', 'Beslut fattat', 'Genomförs'),
  draft('Pågår', 'Utredning pågår'),
  draft('Utreds', 'Utredning pågår', null, 'Kommunen skiljer på utreds och bereds'),
  draft('Avvisad', 'Ej längre listad'),
  draft('Delvis', 'Beslut fattat', 'Genomförs delvis'),
]

function falunStore() {
  const label = (raw_decision) => ({
    municipality_safe_name: 'falun-2080',
    raw_decision,
    title: raw_decision,
    votes: 1,
  })
  const mapping = (raw_decision, standardized_decision, utfall = null) => ({
    municipality_safe_name: 'falun-2080',
    raw_decision,
    standardized_decision,
    utfall,
    needs_new_value_note: null,
  })
  return createMemoryOpsDecisionStore({
    kommuner: [FALUN],
    mappings: [
      mapping('Avslag', 'Beslut fattat', 'Genomförs ej'),
      mapping('Pågår', 'Röstning pågår'),
      mapping('Utreds', 'Utredning pågår'),
      mapping('Avvisad', 'Avvisat utan publicering'),
      mapping('Delvis', 'Beslut fattat', 'Genomförs'),
    ],
    proposals: ['Avslag', 'Beslutad', 'Pågår', 'Utreds', 'Avvisad', 'Delvis'].map(label),
    preview: { before: BEFORE, after: AFTER },
  })
}

/** Record what the store is asked to preview. */
function recordPreviews(store) {
  const requests = []
  const previewDrafts = store.previewDrafts.bind(store)
  store.previewDrafts = async (municipalitySafeName, drafts) => {
    requests.push({ municipalitySafeName, drafts })
    return previewDrafts(municipalitySafeName, drafts)
  }
  return requests
}

function request(drafts) {
  return { providedSecret: ADMIN_SECRET, municipalitySafeName: 'falun-2080', drafts }
}

describe('previewOpsDecisionDrafts', () => {
  it('counts, from the view before and after the drafts, the Förslag that change label, become hidden or visible, and the Aktiva among them', async () => {
    const result = await previewOpsDecisionDrafts(
      { adminSecret: ADMIN_SECRET, store: falunStore() },
      request(DRAFTS),
    )

    assert.equal(result.status, 200)
    assert.deepEqual(result.body, {
      // a1, a2, b1, p1, p2 and d1. Not u1: only flagged. Not h1: hidden before
      // and after, so a visitor sees no chip either way (ADR 0015). Not x1.
      changing_label: 6,
      becoming_hidden: 2,
      becoming_visible: 1,
      // p1 and p2 stop being Röstning pågår.
      aktiva_affected: 2,
    })
  })

  it('hands the store the checked drafts, once, so the database resolves them', async () => {
    const store = falunStore()
    const requests = recordPreviews(store)

    await previewOpsDecisionDrafts(
      { adminSecret: ADMIN_SECRET, store },
      request([draft('Utreds', 'Utredning pågår', null, '  Kommunen skiljer på utreds och bereds  ')]),
    )

    assert.deepEqual(requests, [
      {
        municipalitySafeName: 'falun-2080',
        drafts: [draft('Utreds', 'Utredning pågår', null, 'Kommunen skiljer på utreds och bereds')],
      },
    ])
  })

  it('refuses a set with any refused draft before the database is asked', async () => {
    for (const refused of [
      draft('Avslag', 'Utredning pågår', 'Genomförs'),
      draft('Avslag', 'Röstning pågår'),
      draft('Avslag', 'Beslut fattat', 'Bifall'),
      draft('Bifallen', 'Beslut fattat'),
      draft('Utreds', 'Utredning pågår', null, '   '),
    ]) {
      const store = falunStore()
      const requests = recordPreviews(store)

      const result = await previewOpsDecisionDrafts(
        { adminSecret: ADMIN_SECRET, store },
        request([draft('Beslutad', 'Beslut fattat'), refused]),
      )

      assert.equal(result.status, 400, JSON.stringify(refused))
      assert.equal(typeof result.body.error, 'string')
      assert.deepEqual(requests, [], JSON.stringify(refused))
    }
  })

  it('answers 401 without the secret and 404 for an unknown Kommun, asking nothing', async () => {
    const store = falunStore()
    const requests = recordPreviews(store)

    const unauthorised = await previewOpsDecisionDrafts(
      { adminSecret: ADMIN_SECRET, store },
      { ...request(DRAFTS), providedSecret: null },
    )
    const unknown = await previewOpsDecisionDrafts(
      { adminSecret: ADMIN_SECRET, store },
      { ...request(DRAFTS), municipalitySafeName: 'atlantis-9999' },
    )

    assert.equal(unauthorised.status, 401)
    assert.equal(unknown.status, 404)
    assert.deepEqual(requests, [])
  })
})
