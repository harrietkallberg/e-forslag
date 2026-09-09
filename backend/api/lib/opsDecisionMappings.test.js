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

describe('getOpsDecisionWorkspace', () => {
  it('rejects a missing secret without reading mappings', async () => {
    const store = createMemoryOpsDecisionStore({
      mappings: [
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Avslag',
          standardized_decision: 'Genomförs ej',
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

  it('shows existing mappings plus unmapped labels for a Kommun', async () => {
    const store = createMemoryOpsDecisionStore({
      mappings: [
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Avslag',
          standardized_decision: 'Genomförs ej',
        },
        {
          municipality_safe_name: 'malmo-1280',
          raw_decision: 'Bifallen',
          standardized_decision: 'Genomförs',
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
        standardized_decision: 'Genomförs ej',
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
      },
    ])
    assert.deepEqual(workspace.body.unmapped, ['Avslag'])

    // Status is a join now: the mapping row is the only thing that changes,
    // and every Förslag picks it up on the next read of proposals_public.
    for (const [municipality, matterId] of [
      ['falun-2080', 'a'],
      ['falun-2080', 'b'],
      ['falun-2080', 'c'],
      ['malmo-1280', 'd'],
    ]) {
      const proposal = await store.getProposal(municipality, matterId)
      assert.equal(proposal.standardized_decision, null)
    }
  })

  it('rejects Röstning pågår and the old six-label set as mapping targets', async () => {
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

    for (const standardizedDecision of ['Röstning pågår', 'Avslag', 'Beslutad']) {
      const result = await upsertOpsDecisionMapping(authDeps(store), {
        providedSecret: ADMIN_SECRET,
        municipalitySafeName: 'falun-2080',
        rawDecision: 'Avslag',
        standardizedDecision,
      })
      assert.equal(result.status, 400)
    }

    const workspace = await getOpsDecisionWorkspace(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
    })
    assert.deepEqual(workspace.body.mappings, [])
    assert.deepEqual(workspace.body.unmapped, ['Avslag'])
    const a = await store.getProposal('falun-2080', 'a')
    assert.equal(a.standardized_decision, null)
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
          standardized_decision: 'Genomförs ej',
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

    const result = await upsertOpsDecisionMapping(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
      rawDecision: 'Avslag',
      standardizedDecision: 'Beslut fattat',
    })

    assert.equal(result.status, 200)
    assert.deepEqual(result.body.mappings, [
      { raw_decision: 'Avslag', standardized_decision: 'Beslut fattat' },
    ])
    const proposal = await store.getProposal('falun-2080', 'a')
    assert.equal(proposal.standardized_decision, null)
  })
})
