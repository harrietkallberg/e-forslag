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
          progress_num: 4,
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
          progress_num: 4,
        },
        {
          municipality_safe_name: 'malmo-1280',
          raw_decision: 'Bifallen',
          standardized_decision: 'Genomförs',
          progress_num: 3,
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
        progress_num: 4,
      },
    ])
    assert.deepEqual(result.body.unmapped, ['Beslutad'])
  })
})

describe('upsertOpsDecisionMapping', () => {
  it('upserts the mapping and immediately re-applies Status to matching Förslag', async () => {
    const store = createMemoryOpsDecisionStore({
      proposals: [
        {
          municipality_safe_name: 'falun-2080',
          matter_id: 'a',
          raw_decision: 'Beslutad',
          standardized_decision: null,
          progress_num: null,
        },
        {
          municipality_safe_name: 'falun-2080',
          matter_id: 'b',
          raw_decision: 'Beslutad',
          standardized_decision: null,
          progress_num: 2,
        },
        {
          municipality_safe_name: 'falun-2080',
          matter_id: 'c',
          raw_decision: 'Avslag',
          standardized_decision: null,
          progress_num: null,
        },
        {
          municipality_safe_name: 'malmo-1280',
          matter_id: 'd',
          raw_decision: 'Beslutad',
          standardized_decision: null,
          progress_num: null,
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
        progress_num: null,
      },
    ])
    assert.deepEqual(workspace.body.unmapped, ['Avslag'])

    const a = await store.getProposal('falun-2080', 'a')
    const b = await store.getProposal('falun-2080', 'b')
    const c = await store.getProposal('falun-2080', 'c')
    const d = await store.getProposal('malmo-1280', 'd')
    assert.equal(a.standardized_decision, 'Beslut fattat')
    assert.equal(a.progress_num, null)
    assert.equal(b.standardized_decision, 'Beslut fattat')
    assert.equal(b.progress_num, null)
    assert.equal(c.standardized_decision, null)
    assert.equal(d.standardized_decision, null)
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

  it('keeps progress_num when Status is unchanged and applies #62 when Status changes', async () => {
    const store = createMemoryOpsDecisionStore({
      mappings: [
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Avslag',
          standardized_decision: 'Genomförs ej',
          progress_num: 4,
        },
      ],
      proposals: [
        {
          municipality_safe_name: 'falun-2080',
          matter_id: 'a',
          raw_decision: 'Avslag',
          standardized_decision: 'Genomförs ej',
          progress_num: 4,
        },
      ],
    })

    const sameStatus = await upsertOpsDecisionMapping(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
      rawDecision: 'Avslag',
      standardizedDecision: 'Genomförs ej',
    })
    assert.equal(sameStatus.status, 200)
    assert.equal(sameStatus.body.mappings[0].progress_num, 4)
    assert.equal(
      (await store.getProposal('falun-2080', 'a')).progress_num,
      4,
    )

    const newStatus = await upsertOpsDecisionMapping(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
      rawDecision: 'Avslag',
      standardizedDecision: 'Avvisat utan publicering',
    })
    assert.equal(newStatus.status, 200)
    assert.equal(newStatus.body.mappings[0].progress_num, null)
    const proposal = await store.getProposal('falun-2080', 'a')
    assert.equal(proposal.standardized_decision, 'Avvisat utan publicering')
    assert.equal(proposal.progress_num, null)
  })

  it('writes null progress_num for new mapping rows', async () => {
    const store = createMemoryOpsDecisionStore({
      proposals: [
        {
          municipality_safe_name: 'falun-2080',
          matter_id: 'a',
          raw_decision: 'Beslutad',
          standardized_decision: null,
          progress_num: 3,
        },
      ],
    })

    const result = await upsertOpsDecisionMapping(authDeps(store), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
      rawDecision: 'Beslutad',
      standardizedDecision: 'Ej längre listad',
    })

    assert.equal(result.status, 200)
    assert.equal(result.body.mappings[0].progress_num, null)
    const proposal = await store.getProposal('falun-2080', 'a')
    assert.equal(proposal.standardized_decision, 'Ej längre listad')
    assert.equal(proposal.progress_num, null)
  })

  it('keeps progress_num when retargeting between mapped Avslutade Status values', async () => {
    const store = createMemoryOpsDecisionStore({
      mappings: [
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Avslag',
          standardized_decision: 'Genomförs ej',
          progress_num: 4,
        },
      ],
      proposals: [
        {
          municipality_safe_name: 'falun-2080',
          matter_id: 'a',
          raw_decision: 'Avslag',
          standardized_decision: 'Genomförs ej',
          progress_num: 4,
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
    assert.equal(result.body.mappings[0].progress_num, 4)
    assert.equal(
      (await store.getProposal('falun-2080', 'a')).progress_num,
      4,
    )
  })

  it('does not keep a mapping when reapplication to Förslag fails', async () => {
    const inner = createMemoryOpsDecisionStore({
      proposals: [
        {
          municipality_safe_name: 'falun-2080',
          matter_id: 'a',
          raw_decision: 'Beslutad',
          standardized_decision: null,
          progress_num: null,
        },
      ],
    })
    const store = {
      ...inner,
      async reapplyToProposals() {
        throw new Error('proposals update failed')
      },
    }

    await assert.rejects(
      () =>
        upsertOpsDecisionMapping(authDeps(store), {
          providedSecret: ADMIN_SECRET,
          municipalitySafeName: 'falun-2080',
          rawDecision: 'Beslutad',
          standardizedDecision: 'Beslut fattat',
        }),
      { message: 'proposals update failed' },
    )

    const workspace = await getOpsDecisionWorkspace(authDeps(inner), {
      providedSecret: ADMIN_SECRET,
      municipalitySafeName: 'falun-2080',
    })
    assert.deepEqual(workspace.body.mappings, [])
    assert.deepEqual(workspace.body.unmapped, ['Beslutad'])
    const proposal = await inner.getProposal('falun-2080', 'a')
    assert.equal(proposal.standardized_decision, null)
  })
})
