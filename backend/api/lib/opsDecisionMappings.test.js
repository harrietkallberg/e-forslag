import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  createMemoryOpsDecisionStore,
  getOpsDecisionWorkspace,
  listFlaggedDecisionMappings,
  previewOpsDecisionDrafts,
  saveOpsDecisionDrafts,
  upsertOpsDecisionMapping,
} from './opsDecisionMappings.js'

const ADMIN_SECRET = 'correct-secret-32-chars-minimum!'

/** Falun with a Tröskel an operator confirmed (ADR 0010). */
const FALUN = {
  safe_name: 'falun-2080',
  proper_name: 'Falun',
  voting_threshold: 40,
  voting_threshold_manually_verified: true,
}

const MALMO = {
  safe_name: 'malmo-1280',
  proper_name: 'Malmö',
  voting_threshold: null,
  voting_threshold_manually_verified: false,
}

/** A store that knows Falun, so its workspace can be read. A seed may name other Kommuner. */
function falunStore(seed = {}) {
  return createMemoryOpsDecisionStore({ kommuner: [FALUN], ...seed })
}

/** The mapped labels of a workspace body, as the mapping rows they stand for. */
function mappedLabels(body) {
  return body.labels
    .filter((label) => label.standardized_decision !== null)
    .map(({ raw_decision, standardized_decision, utfall }) => ({
      raw_decision,
      standardized_decision,
      utfall,
    }))
}

/** The raw labels of a workspace body that nobody has mapped. */
function unmappedLabels(body) {
  return body.labels
    .filter((label) => label.standardized_decision === null)
    .map((label) => label.raw_decision)
}

function authDeps(store) {
  return {
    adminSecret: ADMIN_SECRET,
    store,
  }
}

/** Record every mapping write so a test can assert what was written, and how often. */
function recordWrites(store) {
  const writes = []
  const applyMapping = store.applyMapping.bind(store)
  store.applyMapping = async (row) => {
    writes.push(row)
    return applyMapping(row)
  }
  return writes
}

describe('getOpsDecisionWorkspace', () => {
  it('rejects a missing secret without reading mappings', async () => {
    const store = falunStore({
      mappings: [
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Avslag',
          standardized_decision: 'Beslut fattat',
          utfall: 'Genomförs ej',
        },
      ],
    })

    const result = await getOpsDecisionWorkspace(authDeps(store), {
      providedSecret: null,
      municipalitySafeName: 'falun-2080',
    })

    assert.equal(result.status, 401)
    assert.equal(store.listedMappings(), false)
    const body = JSON.stringify(result.body)
    assert.equal(body.includes('Avslag'), false)
  })

  it('shows the Tröskel and every raw label, mapped and unmapped, with its Förslag, votes, examples and mapping', async () => {
    const forslag = (raw_decision, title, votes, extra = {}) => ({
      municipality_safe_name: 'falun-2080',
      raw_decision,
      title,
      votes,
      voting_active: false,
      delisted_at: null,
      ...extra,
    })
    const store = falunStore({
      kommuner: [FALUN, MALMO],
      mappings: [
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Avslag',
          standardized_decision: 'Beslut fattat',
          utfall: 'Genomförs ej',
          needs_new_value_note: null,
        },
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Utreds',
          standardized_decision: 'Utredning pågår',
          utfall: null,
          needs_new_value_note: 'Kommunen skiljer på utreds och bereds',
        },
        {
          municipality_safe_name: 'malmo-1280',
          raw_decision: 'Bifallen',
          standardized_decision: 'Beslut fattat',
          utfall: 'Genomförs',
          needs_new_value_note: null,
        },
      ],
      proposals: [
        forslag('Avslag', 'Fler bänkar', 10),
        forslag('Avslag', 'Ny lekplats', 45),
        forslag('Avslag', 'Hundrastgård', 60),
        forslag('Avslag', 'Belysning i parken', 50),
        forslag('Beslutad', 'Cykelbana', 40),
        forslag('Beslutad', 'Utegym', null),
        // Still open, and no label to map: never a row in the workspace.
        forslag(null, 'Pågående', 12, { voting_active: true }),
        forslag('   ', 'Tom etikett', 3),
        // ADR 0002's sentinel is protected: its row can't be remapped here.
        forslag('Ej längre listad', 'Borttagen', 7),
        { ...forslag('Ny', 'Malmös', 99), municipality_safe_name: 'malmo-1280' },
      ],
    })

    const result = await getOpsDecisionWorkspace(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
    })

    assert.equal(result.status, 200)
    assert.deepEqual(result.body.kommun, {
      safe_name: 'falun-2080',
      proper_name: 'Falun',
      troskel: 40,
      troskel_manually_verified: true,
    })
    // Unmapped first — each is an outage for its Förslag (ADR 0009) — then by
    // how many Förslag carry the label. A mapped label no Förslag carries
    // still shows, so it can be seen and corrected.
    assert.deepEqual(result.body.labels, [
      {
        raw_decision: 'Beslutad',
        forslag: 2,
        // Votes against the Tröskel of 40: the Förslag at exactly 40 reached
        // it; the one with no vote count is neither counted nor averaged.
        reached_troskel: 1,
        median_votes: 40,
        example_titles: ['Cykelbana', 'Utegym'],
        standardized_decision: null,
        utfall: null,
        needs_new_value_note: null,
      },
      {
        raw_decision: 'Avslag',
        forslag: 4,
        reached_troskel: 3,
        median_votes: 47.5,
        // A few, the most-voted first.
        example_titles: ['Hundrastgård', 'Belysning i parken', 'Ny lekplats'],
        standardized_decision: 'Beslut fattat',
        utfall: 'Genomförs ej',
        needs_new_value_note: null,
      },
      {
        raw_decision: 'Utreds',
        forslag: 0,
        reached_troskel: 0,
        median_votes: null,
        example_titles: [],
        standardized_decision: 'Utredning pågår',
        utfall: null,
        needs_new_value_note: 'Kommunen skiljer på utreds och bereds',
      },
    ])
  })

  it('counts nobody as reaching a Tröskel the Kommun has none of', async () => {
    const store = falunStore({
      kommuner: [{ ...FALUN, voting_threshold: null, voting_threshold_manually_verified: false }],
      proposals: [
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Beslutad',
          title: 'Cykelbana',
          votes: 400,
          voting_active: false,
          delisted_at: null,
        },
      ],
    })

    const result = await getOpsDecisionWorkspace(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
    })

    assert.equal(result.body.kommun.troskel, null)
    assert.equal(result.body.labels[0].reached_troskel, null)
    assert.equal(result.body.labels[0].median_votes, 400)
  })

  it('answers 404 for a Kommun that does not exist', async () => {
    const store = falunStore({ kommuner: [FALUN] })

    const result = await getOpsDecisionWorkspace(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'atlantis-9999',
    })

    assert.equal(result.status, 404)
  })
})

describe('upsertOpsDecisionMapping', () => {
  it('upserts the mapping without stamping Status onto Förslag (ADR 0009)', async () => {
    const store = falunStore({
      proposals: [
        {
          municipality_safe_name: 'falun-2080',
          matter_id: 'a',
          raw_decision: 'Beslutad',
          standardized_decision: null,
        },
        {
          municipality_safe_name: 'falun-2080',
          matter_id: 'b',
          raw_decision: 'Beslutad',
          standardized_decision: null,
        },
        {
          municipality_safe_name: 'falun-2080',
          matter_id: 'c',
          raw_decision: 'Avslag',
          standardized_decision: null,
        },
        {
          municipality_safe_name: 'malmo-1280',
          matter_id: 'd',
          raw_decision: 'Beslutad',
          standardized_decision: null,
        },
      ],
    })

    const writes = recordWrites(store)
    const result = await upsertOpsDecisionMapping(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
      rawDecision: 'Beslutad',
      standardizedDecision: 'Beslut fattat',
    })

    assert.equal(result.status, 200)
    const workspace = await getOpsDecisionWorkspace(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
    })
    assert.deepEqual(mappedLabels(workspace.body), [
      {
        raw_decision: 'Beslutad',
        standardized_decision: 'Beslut fattat',
        utfall: null,
      },
    ])
    assert.deepEqual(unmappedLabels(workspace.body), ['Avslag'])

    // Status is a join now: one mapping row is written and nothing else, and
    // every Förslag picks it up on the next read of proposals_public. The
    // store has no way to write a Förslag at all — see its doc comment.
    // No Utfall was sent, so none is written: whether the row keeps one is
    // the store's to decide, in the same statement as the Status.
    assert.deepEqual(writes, [
      {
        municipality_safe_name: 'falun-2080',
        raw_decision: 'Beslutad',
        standardized_decision: 'Beslut fattat',
      },
    ])
  })

  it('rejects Röstning pågår, the old labels, and the two Statusar that became Utfall', async () => {
    const store = falunStore({
      proposals: [
        {
          municipality_safe_name: 'falun-2080',
          matter_id: 'a',
          raw_decision: 'Avslag',
          standardized_decision: null,
        },
      ],
    })

    const writes = recordWrites(store)
    for (const standardizedDecision of [
      'Röstning pågår',
      'Avslag',
      'Beslutad',
      'Genomförs',
      'Genomförs ej',
    ]) {
      const result = await upsertOpsDecisionMapping(authDeps(store), {
        providedSecret: ADMIN_SECRET,
        municipalitySafeName: 'falun-2080',
        rawDecision: 'Avslag',
        standardizedDecision,
      })
      assert.equal(result.status, 400, standardizedDecision)
    }

    const workspace = await getOpsDecisionWorkspace(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
    })
    assert.deepEqual(mappedLabels(workspace.body), [])
    assert.deepEqual(unmappedLabels(workspace.body), ['Avslag'])
    assert.deepEqual(writes, [])
  })

  it('surfaces a failed mapping write instead of reporting success', async () => {
    const store = falunStore({
      proposals: [
        {
          municipality_safe_name: 'falun-2080',
          matter_id: 'a',
          raw_decision: 'Beslutad',
          standardized_decision: null,
        },
      ],
    })
    store.applyMapping = async () => {
      throw new Error('decision_mappings upsert failed')
    }

    await assert.rejects(
      () =>
        upsertOpsDecisionMapping(authDeps(store), {
          providedSecret: ADMIN_SECRET,
          municipalitySafeName: 'falun-2080',
          rawDecision: 'Beslutad',
          standardizedDecision: 'Beslut fattat',
        }),
      { message: 'decision_mappings upsert failed' },
    )

    const workspace = await getOpsDecisionWorkspace(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
    })
    assert.deepEqual(mappedLabels(workspace.body), [])
    assert.deepEqual(unmappedLabels(workspace.body), ['Beslutad'])
  })

  it('a remapped label is a single row change, not a rewrite of every Förslag', async () => {
    const store = falunStore({
      mappings: [
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Avslag',
          standardized_decision: 'Beslut fattat',
          utfall: 'Genomförs ej',
        },
      ],
      proposals: [
        {
          municipality_safe_name: 'falun-2080',
          matter_id: 'a',
          raw_decision: 'Avslag',
          standardized_decision: null,
        },
      ],
    })

    const writes = recordWrites(store)
    const result = await upsertOpsDecisionMapping(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
      rawDecision: 'Avslag',
      standardizedDecision: 'Utredning pågår',
    })

    assert.equal(result.status, 200)
    // One row carries the label's whole meaning, so moving it off Beslut
    // fattat takes its Utfall with it.
    assert.deepEqual(mappedLabels(result.body), [
      { raw_decision: 'Avslag', standardized_decision: 'Utredning pågår', utfall: null },
    ])
    // Retargeting an already-mapped label is still one row, not 7,579.
    assert.equal(writes.length, 1)
    assert.equal(writes[0].standardized_decision, 'Utredning pågår')
    assert.equal('progress_num' in writes[0], false)
  })
})

describe('Utfall on a decision mapping (ADR 0015)', () => {
  function emptyStore() {
    return falunStore({
      proposals: [
        { municipality_safe_name: 'falun-2080', matter_id: 'a', raw_decision: 'Delvis bifall' },
      ],
    })
  }

  it('writes an Utfall beside Beslut fattat and reads it back', async () => {
    const store = emptyStore()
    const writes = recordWrites(store)

    const result = await upsertOpsDecisionMapping(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
      rawDecision: 'Delvis bifall',
      standardizedDecision: 'Beslut fattat',
      utfall: 'Genomförs delvis',
    })

    assert.equal(result.status, 200)
    assert.deepEqual(mappedLabels(result.body), [
      {
        raw_decision: 'Delvis bifall',
        standardized_decision: 'Beslut fattat',
        utfall: 'Genomförs delvis',
      },
    ])
    assert.deepEqual(unmappedLabels(result.body), [])
    assert.equal(writes.length, 1)
    assert.equal(writes[0].utfall, 'Genomförs delvis')
  })

  it('rejects an Utfall beside any Status other than Beslut fattat', async () => {
    const store = emptyStore()
    const writes = recordWrites(store)

    for (const standardizedDecision of [
      'Avvisat utan publicering',
      'Utreds ej, för få röster',
      'Ej längre listad',
      'Utredning pågår',
    ]) {
      const result = await upsertOpsDecisionMapping(authDeps(store), {
        providedSecret: ADMIN_SECRET,
        municipalitySafeName: 'falun-2080',
        rawDecision: 'Delvis bifall',
        standardizedDecision,
        utfall: 'Genomförs delvis',
      })
      assert.equal(result.status, 400, standardizedDecision)
      assert.equal(typeof result.body.error, 'string')
    }
    assert.deepEqual(writes, [])
  })

  it('rejects a value outside the four as an Utfall', async () => {
    const store = emptyStore()
    const writes = recordWrites(store)

    for (const utfall of ['Bifall', 'Beslut fattat', 'genomförs']) {
      const result = await upsertOpsDecisionMapping(authDeps(store), {
        providedSecret: ADMIN_SECRET,
        municipalitySafeName: 'falun-2080',
        rawDecision: 'Delvis bifall',
        standardizedDecision: 'Beslut fattat',
        utfall,
      })
      assert.equal(result.status, 400, utfall)
    }
    assert.deepEqual(writes, [])
  })

  function decidedStore() {
    return falunStore({
      mappings: [
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Genomförs delvis',
          standardized_decision: 'Beslut fattat',
          utfall: 'Genomförs delvis',
        },
      ],
    })
  }

  it('keeps the Utfall a row has when a save says nothing about it', async () => {
    // The ops page that predates Utfall sends only a Status. Re-saving one of
    // the rows migration 0005 rewrote must not quietly turn its visitor chip
    // back into Beslut fattat.
    const store = decidedStore()

    const result = await upsertOpsDecisionMapping(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
      rawDecision: 'Genomförs delvis',
      standardizedDecision: 'Beslut fattat',
    })

    assert.equal(result.status, 200)
    assert.deepEqual(mappedLabels(result.body), [
      {
        raw_decision: 'Genomförs delvis',
        standardized_decision: 'Beslut fattat',
        utfall: 'Genomförs delvis',
      },
    ])
  })

  it('clears the Utfall when a save says null', async () => {
    const store = decidedStore()

    const result = await upsertOpsDecisionMapping(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
      rawDecision: 'Genomförs delvis',
      standardizedDecision: 'Beslut fattat',
      utfall: null,
    })

    assert.equal(result.status, 200)
    assert.equal(mappedLabels(result.body)[0].utfall, null)
  })
})

/**
 * One Falun, worked by hand. Every count below comes from this table, not
 * from the code: which Förslag carry which label, and what the view makes of
 * each (ADR 0009, 0011, 0015).
 *
 *   label      Förslag                    mapped to today
 *   Avslag     3, one delisted            Beslut fattat + Genomförs ej
 *   Pågår      2, both voting_active      Röstning pågår (a legacy row: Aktiva)
 *   Beslutad   2                          — (unmapped: hidden)
 *   Utreds     1                          Utredning pågår
 *   (none)     1, voting_active           — (Röstning pågår, no label to map)
 */
function previewStore() {
  const forslag = (raw_decision, extra = {}) => ({
    municipality_safe_name: 'falun-2080',
    raw_decision,
    title: `Förslag om ${raw_decision}`,
    votes: 10,
    voting_active: false,
    delisted_at: null,
    ...extra,
  })
  const mapping = (raw_decision, standardized_decision, utfall = null) => ({
    municipality_safe_name: 'falun-2080',
    raw_decision,
    standardized_decision,
    utfall,
    needs_new_value_note: null,
  })
  return falunStore({
    mappings: [
      mapping('Avslag', 'Beslut fattat', 'Genomförs ej'),
      mapping('Pågår', 'Röstning pågår'),
      mapping('Utreds', 'Utredning pågår'),
    ],
    proposals: [
      forslag('Avslag'),
      forslag('Avslag'),
      forslag('Avslag', { delisted_at: '2026-09-01T00:00:00+00:00' }),
      forslag('Pågår', { voting_active: true }),
      forslag('Pågår', { voting_active: true }),
      forslag('Beslutad'),
      forslag('Beslutad'),
      forslag('Utreds'),
      forslag(null, { voting_active: true }),
    ],
  })
}

function draft(raw_decision, standardized_decision, utfall = null, needs_new_value_note = null) {
  return { raw_decision, standardized_decision, utfall, needs_new_value_note }
}

describe('previewOpsDecisionDrafts', () => {
  it('counts the Förslag that change, become hidden, become visible, and the Aktiva among them', async () => {
    const store = previewStore()

    const result = await previewOpsDecisionDrafts(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
      drafts: [
        // Two Förslag leave visitor surfaces; the delisted third was already
        // Ej längre listad, which beats any mapping, so it does not change.
        draft('Avslag', 'Avvisat utan publicering'),
        // An unmapped label hides its Förslag; mapping it shows both.
        draft('Beslutad', 'Beslut fattat', 'Genomförs'),
        // Both still visible, but no longer Röstning pågår: Aktiva affected.
        draft('Pågår', 'Utredning pågår'),
        // The same Status as today, only flagged: nothing a visitor sees moves.
        draft('Utreds', 'Utredning pågår', null, 'Kommunen skiljer på utreds och bereds'),
      ],
    })

    assert.equal(result.status, 200)
    assert.deepEqual(result.body, {
      changing_label: 6,
      becoming_hidden: 2,
      becoming_visible: 2,
      aktiva_affected: 2,
    })
  })

  it('shows Förslag becoming hidden, and writes nothing', async () => {
    const store = previewStore()
    const before = await getOpsDecisionWorkspace(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
    })

    const result = await previewOpsDecisionDrafts(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
      drafts: [draft('Utreds', 'Ej längre listad')],
    })

    assert.deepEqual(result.body, {
      changing_label: 1,
      becoming_hidden: 1,
      becoming_visible: 0,
      aktiva_affected: 0,
    })
    const after = await getOpsDecisionWorkspace(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
    })
    assert.deepEqual(after.body, before.body)
  })

  it('counts a change of Utfall alone as a change of label', async () => {
    const store = previewStore()

    const result = await previewOpsDecisionDrafts(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
      drafts: [draft('Avslag', 'Beslut fattat', 'Genomförs delvis')],
    })

    assert.deepEqual(result.body, {
      changing_label: 2,
      becoming_hidden: 0,
      becoming_visible: 0,
      aktiva_affected: 0,
    })
  })

  it('rejects a missing secret', async () => {
    const result = await previewOpsDecisionDrafts(authDeps(previewStore()), {
      providedSecret: null,
      municipalitySafeName: 'falun-2080',
      drafts: [draft('Avslag', 'Utredning pågår')],
    })

    assert.equal(result.status, 401)
  })
})

/** Record every set of drafts the store is asked to apply. */
function recordBatches(store) {
  const batches = []
  const applyDrafts = store.applyDrafts.bind(store)
  store.applyDrafts = async (municipalitySafeName, drafts) => {
    batches.push({ municipalitySafeName, drafts })
    return applyDrafts(municipalitySafeName, drafts)
  }
  return batches
}

function falunRequest(drafts) {
  return { providedSecret: ADMIN_SECRET, municipalitySafeName: 'falun-2080', drafts }
}

async function falunWorkspace(store) {
  const result = await getOpsDecisionWorkspace(authDeps(store), {
    providedSecret: ADMIN_SECRET,
    municipalitySafeName: 'falun-2080',
  })
  return result.body
}

describe('saveOpsDecisionDrafts', () => {
  it('applies every draft in one write and answers with the workspace', async () => {
    const store = previewStore()
    const batches = recordBatches(store)

    const result = await saveOpsDecisionDrafts(
      authDeps(store),
      falunRequest([
        draft('Beslutad', 'Beslut fattat', 'Genomförs'),
        draft('Avslag', 'Utredning pågår'),
        draft('Pågår', 'Utredning pågår'),
      ]),
    )

    assert.equal(result.status, 200)
    assert.deepEqual(mappedLabels(result.body), [
      { raw_decision: 'Avslag', standardized_decision: 'Utredning pågår', utfall: null },
      { raw_decision: 'Beslutad', standardized_decision: 'Beslut fattat', utfall: 'Genomförs' },
      { raw_decision: 'Pågår', standardized_decision: 'Utredning pågår', utfall: null },
      { raw_decision: 'Utreds', standardized_decision: 'Utredning pågår', utfall: null },
    ])
    assert.deepEqual(unmappedLabels(result.body), [])
    // One transaction: the store is handed the whole set once, never a row at
    // a time that could stop half-way.
    assert.equal(batches.length, 1)
    assert.equal(batches[0].drafts.length, 3)
  })

  it('writes nothing when any draft in the set is refused', async () => {
    for (const refused of [
      // Utfall only with Beslut fattat (ADR 0015).
      draft('Avslag', 'Utredning pågår', 'Genomförs'),
      // Outside the six Statusar, or the one ops can't map to (ADR 0011).
      draft('Avslag', 'Genomförs'),
      draft('Avslag', 'Röstning pågår'),
      // Outside the four Utfall.
      draft('Avslag', 'Beslut fattat', 'Bifall'),
      // A label this Kommun never published.
      draft('Bifallen', 'Beslut fattat'),
      // The same label twice: which one would win?
      draft('Beslutad', 'Utredning pågår'),
    ]) {
      const store = previewStore()
      const batches = recordBatches(store)
      const before = await falunWorkspace(store)

      const result = await saveOpsDecisionDrafts(
        authDeps(store),
        falunRequest([draft('Beslutad', 'Beslut fattat'), refused]),
      )

      assert.equal(result.status, 400, JSON.stringify(refused))
      assert.equal(typeof result.body.error, 'string')
      assert.deepEqual(batches, [], JSON.stringify(refused))
      assert.deepEqual(await falunWorkspace(store), before)
    }
  })

  it('refuses a draft that leaves out its Utfall or its note, rather than guessing', async () => {
    for (const incomplete of [
      { raw_decision: 'Avslag', standardized_decision: 'Beslut fattat', needs_new_value_note: null },
      { raw_decision: 'Avslag', standardized_decision: 'Beslut fattat', utfall: null },
    ]) {
      const store = previewStore()
      const batches = recordBatches(store)

      const result = await saveOpsDecisionDrafts(authDeps(store), falunRequest([incomplete]))

      assert.equal(result.status, 400)
      assert.deepEqual(batches, [])
    }
  })

  it('refuses an empty set', async () => {
    const result = await saveOpsDecisionDrafts(authDeps(previewStore()), falunRequest([]))

    assert.equal(result.status, 400)
  })

  it('surfaces a failed write instead of reporting success', async () => {
    const store = previewStore()
    store.applyDrafts = async () => {
      throw new Error('decision_mappings batch failed')
    }

    await assert.rejects(
      () => saveOpsDecisionDrafts(authDeps(store), falunRequest([draft('Avslag', 'Utredning pågår')])),
      { message: 'decision_mappings batch failed' },
    )
  })

  it('answers 404 for an unknown Kommun and 401 without the secret', async () => {
    const store = previewStore()
    const batches = recordBatches(store)

    const unknown = await saveOpsDecisionDrafts(authDeps(store), {
      ...falunRequest([draft('Avslag', 'Utredning pågår')]),
      municipalitySafeName: 'atlantis-9999',
    })
    const unauthorised = await saveOpsDecisionDrafts(authDeps(store), {
      ...falunRequest([draft('Avslag', 'Utredning pågår')]),
      providedSecret: 'wrong',
    })

    assert.equal(unknown.status, 404)
    assert.equal(unauthorised.status, 401)
    assert.deepEqual(batches, [])
  })
})

describe('"behöver nytt värde"', () => {
  function flaggedStore() {
    return falunStore({
      kommuner: [FALUN, MALMO],
      mappings: [
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Avslag',
          standardized_decision: 'Beslut fattat',
          utfall: 'Genomförs ej',
          needs_new_value_note: null,
        },
        {
          municipality_safe_name: 'malmo-1280',
          raw_decision: 'Hänskjuten',
          standardized_decision: 'Utredning pågår',
          utfall: null,
          needs_new_value_note: 'Skickad vidare till regionen, inte utredd här',
        },
      ],
      proposals: [
        { municipality_safe_name: 'falun-2080', raw_decision: 'Avslag', title: 'A', votes: 1 },
        { municipality_safe_name: 'falun-2080', raw_decision: 'Vilande', title: 'B', votes: 2 },
      ],
    })
  }

  it('maps a label to the closest value, flags it with a note, and lists it beside the other flagged rows', async () => {
    const store = flaggedStore()

    const saved = await saveOpsDecisionDrafts(
      authDeps(store),
      falunRequest([
        draft('Vilande', 'Utredning pågår', null, '  Kommunen har pausat ärendet, inget värde säger det  '),
      ]),
    )
    const listed = await listFlaggedDecisionMappings(authDeps(store), {
      providedSecret: ADMIN_SECRET,
    })

    assert.equal(saved.status, 200)
    const vilande = saved.body.labels.find((label) => label.raw_decision === 'Vilande')
    assert.equal(vilande.standardized_decision, 'Utredning pågår')
    assert.equal(vilande.needs_new_value_note, 'Kommunen har pausat ärendet, inget värde säger det')
    assert.equal(listed.status, 200)
    assert.deepEqual(listed.body, {
      flagged: [
        {
          municipality_safe_name: 'falun-2080',
          proper_name: 'Falun',
          raw_decision: 'Vilande',
          standardized_decision: 'Utredning pågår',
          utfall: null,
          needs_new_value_note: 'Kommunen har pausat ärendet, inget värde säger det',
        },
        {
          municipality_safe_name: 'malmo-1280',
          proper_name: 'Malmö',
          raw_decision: 'Hänskjuten',
          standardized_decision: 'Utredning pågår',
          utfall: null,
          needs_new_value_note: 'Skickad vidare till regionen, inte utredd här',
        },
      ],
    })
  })

  it('clears the flag, and its note with it, when a draft says null', async () => {
    const store = falunStore({
      mappings: [
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Avslag',
          standardized_decision: 'Beslut fattat',
          utfall: 'Genomförs ej',
          needs_new_value_note: 'Borde vara Avslag i sak',
        },
      ],
      proposals: [{ municipality_safe_name: 'falun-2080', raw_decision: 'Avslag', title: 'A', votes: 1 }],
    })

    const saved = await saveOpsDecisionDrafts(
      authDeps(store),
      falunRequest([draft('Avslag', 'Beslut fattat', 'Genomförs ej', null)]),
    )
    const listed = await listFlaggedDecisionMappings(authDeps(store), {
      providedSecret: ADMIN_SECRET,
    })

    assert.equal(saved.body.labels[0].needs_new_value_note, null)
    assert.deepEqual(listed.body, { flagged: [] })
  })

  it('refuses a flag whose note says nothing', async () => {
    const store = flaggedStore()
    const batches = recordBatches(store)

    const result = await saveOpsDecisionDrafts(
      authDeps(store),
      falunRequest([draft('Vilande', 'Utredning pågår', null, '   ')]),
    )

    assert.equal(result.status, 400)
    assert.deepEqual(batches, [])
  })

  it('lists nothing without the secret', async () => {
    const result = await listFlaggedDecisionMappings(authDeps(flaggedStore()), {
      providedSecret: null,
    })

    assert.equal(result.status, 401)
    assert.equal(JSON.stringify(result.body).includes('Hänskjuten'), false)
  })
})

describe('previewOpsDecisionDrafts, as a visitor sees it (ADR 0015)', () => {
  it('counts no change of label for a remap between the two hidden Statusar', async () => {
    // A visitor sees nothing before and nothing after: the two hidden
    // Statusar show no chip. Counting these Förslag would inflate the number
    // an operator reads as what visitors will see change.
    const store = falunStore({
      mappings: [
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Avvisad',
          standardized_decision: 'Avvisat utan publicering',
          utfall: null,
          needs_new_value_note: null,
        },
      ],
      proposals: [
        { municipality_safe_name: 'falun-2080', raw_decision: 'Avvisad', title: 'A', votes: 1 },
        { municipality_safe_name: 'falun-2080', raw_decision: 'Avvisad', title: 'B', votes: 2 },
      ],
    })

    const result = await previewOpsDecisionDrafts(
      authDeps(store),
      falunRequest([draft('Avvisad', 'Ej längre listad')]),
    )

    assert.equal(result.status, 200)
    assert.deepEqual(result.body, {
      changing_label: 0,
      becoming_hidden: 0,
      becoming_visible: 0,
      aktiva_affected: 0,
    })
  })
})
