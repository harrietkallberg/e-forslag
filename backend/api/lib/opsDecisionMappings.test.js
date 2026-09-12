import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  createMemoryOpsDecisionStore,
  getOpsDecisionWorkspace,
  upsertOpsDecisionMapping,
} from './opsDecisionMappings.js'

const ADMIN_SECRET = 'correct-secret-32-chars-minimum!'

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
    const store = createMemoryOpsDecisionStore({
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

  it('shows existing mappings, with their Utfall, plus unmapped labels for a Kommun', async () => {
    const store = createMemoryOpsDecisionStore({
      mappings: [
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Avslag',
          standardized_decision: 'Beslut fattat',
          utfall: 'Genomförs ej',
        },
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Utreds',
          standardized_decision: 'Utredning pågår',
          utfall: null,
        },
        {
          municipality_safe_name: 'malmo-1280',
          raw_decision: 'Bifallen',
          standardized_decision: 'Beslut fattat',
          utfall: 'Genomförs',
        },
      ],
      proposals: [
        { municipality_safe_name: 'falun-2080', raw_decision: 'Avslag' },
        { municipality_safe_name: 'falun-2080', raw_decision: 'Beslutad' },
        { municipality_safe_name: 'falun-2080', raw_decision: 'Beslutad' },
        { municipality_safe_name: 'falun-2080', raw_decision: null },
        { municipality_safe_name: 'falun-2080', raw_decision: '   ' },
        { municipality_safe_name: 'falun-2080', raw_decision: 'Ej längre listad' },
        { municipality_safe_name: 'malmo-1280', raw_decision: 'Ny' },
      ],
    })

    const result = await getOpsDecisionWorkspace(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
    })

    assert.equal(result.status, 200)
    assert.deepEqual(result.body.mappings, [
      {
        raw_decision: 'Avslag',
        standardized_decision: 'Beslut fattat',
        utfall: 'Genomförs ej',
      },
      {
        raw_decision: 'Utreds',
        standardized_decision: 'Utredning pågår',
        utfall: null,
      },
    ])
    assert.deepEqual(result.body.unmapped, ['Beslutad'])
  })
})

describe('upsertOpsDecisionMapping', () => {
  it('upserts the mapping without stamping Status onto Förslag (ADR 0009)', async () => {
    const store = createMemoryOpsDecisionStore({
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
    assert.deepEqual(workspace.body.mappings, [
      {
        raw_decision: 'Beslutad',
        standardized_decision: 'Beslut fattat',
        utfall: null,
      },
    ])
    assert.deepEqual(workspace.body.unmapped, ['Avslag'])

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
    const store = createMemoryOpsDecisionStore({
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
    assert.deepEqual(workspace.body.mappings, [])
    assert.deepEqual(workspace.body.unmapped, ['Avslag'])
    assert.deepEqual(writes, [])
  })

  it('surfaces a failed mapping write instead of reporting success', async () => {
    const store = createMemoryOpsDecisionStore({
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
    assert.deepEqual(workspace.body.mappings, [])
    assert.deepEqual(workspace.body.unmapped, ['Beslutad'])
  })

  it('a remapped label is a single row change, not a rewrite of every Förslag', async () => {
    const store = createMemoryOpsDecisionStore({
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
    assert.deepEqual(result.body.mappings, [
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
    return createMemoryOpsDecisionStore({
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
    assert.deepEqual(result.body.mappings, [
      {
        raw_decision: 'Delvis bifall',
        standardized_decision: 'Beslut fattat',
        utfall: 'Genomförs delvis',
      },
    ])
    assert.deepEqual(result.body.unmapped, [])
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
    return createMemoryOpsDecisionStore({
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
    assert.deepEqual(result.body.mappings, [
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
    assert.equal(result.body.mappings[0].utfall, null)
  })
})
