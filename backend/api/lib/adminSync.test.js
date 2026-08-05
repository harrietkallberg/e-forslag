import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { adminSync, createMemoryProposalsStore } from './adminSync.js'

describe('admin-sync reconcile', () => {
  it('after upsert, Förslag not in explicit active set leave Aktivt', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'left-active',
        voting_active: true,
        rostlank: 'https://sjalvservice.example.se/forslag/show/left-active',
        base_url: 'https://sjalvservice.example.se/forslag/',
      },
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'still-active',
        voting_active: true,
        rostlank: 'https://sjalvservice.example.se/forslag/show/still-active',
        base_url: 'https://sjalvservice.example.se/forslag/',
      },
    ])

    await adminSync(
      { proposals },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [
          {
            matter_id: 'still-active',
            voting_active: true,
            rostlank: 'https://sjalvservice.example.se/forslag/show/still-active',
            base_url: 'https://sjalvservice.example.se/forslag/',
          },
        ],
        activeMatterIds: ['still-active'],
        orphanStampAllowed: true,
      },
    )

    const left = await proposals.get('ljusdal-2161', 'left-active')
    const still = await proposals.get('ljusdal-2161', 'still-active')
    assert.equal(left.voting_active, false)
    assert.equal(still.voting_active, true)
  })

  it('stamps orphan Status/Ej längre listad when orphan stamp allowed', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'orphan',
        voting_active: true,
        rostlank: 'https://sjalvservice.example.se/forslag/show/orphan',
      },
    ])

    await adminSync(
      { proposals },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: [],
        orphanStampAllowed: true,
      },
    )

    const orphan = await proposals.get('ljusdal-2161', 'orphan')
    assert.equal(orphan.voting_active, false)
    assert.equal(orphan.progress_num, 4)
    assert.equal(orphan.standardized_decision, 'Avslag')
    assert.equal(orphan.raw_decision, 'Ej längre listad')
  })

  it('skips orphan stamp when not allowed but still deactivates', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'orphan',
        voting_active: true,
        raw_decision: null,
        progress_num: 2,
        standardized_decision: null,
      },
    ])

    await adminSync(
      { proposals },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: [],
        orphanStampAllowed: false,
      },
    )

    const orphan = await proposals.get('ljusdal-2161', 'orphan')
    assert.equal(orphan.voting_active, false)
    assert.equal(orphan.progress_num, 2)
    assert.equal(orphan.raw_decision, null)
  })

  it('does not orphan-stamp a matter that appears in the payload outside the active set', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'archived-hit',
        voting_active: true,
        raw_decision: 'Beslutad',
        progress_num: 2,
      },
    ])

    await adminSync(
      { proposals },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [
          {
            matter_id: 'archived-hit',
            voting_active: false,
            raw_decision: 'Beslutad',
            progress_num: 4,
          },
        ],
        activeMatterIds: [],
        orphanStampAllowed: true,
      },
    )

    const row = await proposals.get('ljusdal-2161', 'archived-hit')
    assert.equal(row.voting_active, false)
    assert.equal(row.raw_decision, 'Beslutad')
    assert.notEqual(row.raw_decision, 'Ej längre listad')
  })

  it('does not orphan-stamp a matter that is archived per the client but has no row in the payload', async () => {
    // Regression test: e.g. an archived-feed matter that yields only an id, with
    // no scrapeable row this run. The server must trust the explicit
    // archived_matter_ids from the client, not just "was it in rows".
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'archived-no-row',
        voting_active: true,
        raw_decision: 'Bifallen',
        progress_num: 4,
      },
    ])

    await adminSync(
      { proposals },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: [],
        archivedMatterIds: ['archived-no-row'],
        orphanStampAllowed: true,
      },
    )

    const row = await proposals.get('ljusdal-2161', 'archived-no-row')
    assert.equal(row.voting_active, false)
    assert.equal(row.raw_decision, 'Bifallen')
    assert.notEqual(row.raw_decision, 'Ej längre listad')
  })

  it('backfills null Röstlänk from baseUrl + matter_id when baseUrl is set', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'needs-link',
        voting_active: true,
        rostlank: null,
      },
    ])

    await adminSync(
      { proposals },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: [],
        orphanStampAllowed: true,
        baseUrl: 'https://sjalvservice.example.se/forslag/',
      },
    )

    const row = await proposals.get('ljusdal-2161', 'needs-link')
    assert.equal(
      row.rostlank,
      'https://sjalvservice.example.se/forslag/show/needs-link',
    )
  })

  it('does not invent Röstlänk without baseUrl', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'no-base',
        voting_active: true,
        rostlank: null,
      },
    ])

    await adminSync(
      { proposals },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: [],
        orphanStampAllowed: true,
      },
    )

    const row = await proposals.get('ljusdal-2161', 'no-base')
    assert.equal(row.rostlank, null)
  })

  it('does not treat payload voting_active alone as the active set', async () => {
    // Payload row claims voting_active=true but is omitted from activeMatterIds —
    // reconcile must deactivate it; leftovers absent from the payload are orphans.
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'stale',
        voting_active: true,
        rostlank: 'https://sjalvservice.example.se/forslag/show/stale',
      },
    ])

    await adminSync(
      { proposals },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [
          {
            matter_id: 'payload-active-flag',
            voting_active: true,
            rostlank: 'https://sjalvservice.example.se/forslag/show/payload-active-flag',
          },
          {
            matter_id: 'explicit-active',
            voting_active: true,
            rostlank: 'https://sjalvservice.example.se/forslag/show/explicit-active',
          },
        ],
        activeMatterIds: ['explicit-active'],
        orphanStampAllowed: true,
      },
    )

    const stale = await proposals.get('ljusdal-2161', 'stale')
    const payloadFlag = await proposals.get('ljusdal-2161', 'payload-active-flag')
    const explicit = await proposals.get('ljusdal-2161', 'explicit-active')

    assert.equal(stale.voting_active, false)
    assert.equal(stale.raw_decision, 'Ej längre listad')
    assert.equal(payloadFlag.voting_active, false)
    assert.notEqual(payloadFlag.raw_decision, 'Ej längre listad')
    assert.equal(explicit.voting_active, true)
  })
})