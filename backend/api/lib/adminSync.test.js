import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { adminSync, createMemoryProposalsStore } from './adminSync.js'

const ORPHAN_FALLBACK = {
  standardized_decision: 'Ej längre listad',
}

describe('admin-sync reconcile', () => {
  it('separates mixed-column bulk rows so failed-detail Förslag keep generated summaries', async () => {
    const original = {
      municipality_safe_name: 'ljusdal-2161',
      matter_id: 'known',
      title: 'Known proposal',
      votes: 3,
      voting_active: true,
      standardized_decision: 'Röstning pågår',
      description: 'Previously fetched description',
      classification_summary: 'Generated classification summary',
      public_summary: 'Generated public summary',
      summary_status: 'complete',
    }
    const proposals = createMemoryProposalsStore([original])
    const memoryUpsert = proposals.upsert
    proposals.upsert = async (municipalitySafeName, rows) => {
      const columns = new Set(rows.flatMap((row) => Object.keys(row)))
      const postgrestRows = rows.map((row) =>
        Object.fromEntries([...columns].map((column) => [column, row[column] ?? null])),
      )
      return memoryUpsert(municipalitySafeName, postgrestRows)
    }

    await adminSync(
      { proposals },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [
          {
            matter_id: 'known',
            title: 'Known proposal',
            votes: 11,
            voting_active: true,
            standardized_decision: 'Röstning pågår',
            description: original.description,
          },
          {
            matter_id: 'changed',
            title: 'Successfully changed proposal',
            votes: 4,
            voting_active: true,
            standardized_decision: 'Röstning pågår',
            description: 'Newly fetched description',
            classification_summary: null,
            public_summary: null,
            summary_status: 'pending',
          },
        ],
        activeMatterIds: ['known', 'changed'],
        archivedMatterIds: [],
        orphanStampAllowed: true,
        orphanFallback: ORPHAN_FALLBACK,
      },
    )

    const saved = await proposals.get('ljusdal-2161', 'known')
    assert.equal(saved.votes, 11)
    assert.equal(saved.classification_summary, original.classification_summary)
    assert.equal(saved.public_summary, original.public_summary)
    assert.equal(saved.summary_status, original.summary_status)
  })

  it('preserves prepared Förslag details and generated state while updating trusted list data', async () => {
    const files = [
      {
        name: 'proposal.pdf',
        source_url: 'https://example.se/file/1',
        storage_path: 'ljusdal-2161/known/0-proposal.pdf',
      },
    ]
    const existing = {
      municipality_safe_name: 'ljusdal-2161',
      matter_id: 'known',
      title: 'Known proposal',
      votes: 3,
      voting_active: true,
      standardized_decision: 'Röstning pågår',
      description: 'Previously fetched description',
      summary: 'Previously fetched source summary',
      files,
      classification_summary: 'Generated classification summary',
      public_summary: 'Generated public summary',
      summary_status: 'complete',
      summary_status_reason: 'Previously completed',
      summary_attempts: 2,
      summary_version: 1,
      summary_source_hash: 'existing-summary-hash',
      content_hash: 'existing-content-hash',
      amne: 'Trafik',
      embedding: [0.1, 0.2],
      needs_embed: false,
    }
    const proposals = createMemoryProposalsStore([existing])

    await adminSync(
      { proposals },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [
          {
            matter_id: 'known',
            title: 'Known proposal',
            votes: 11,
            voting_active: true,
            standardized_decision: 'Röstning pågår',
            description: existing.description,
            summary: existing.summary,
            files,
            summary_status: existing.summary_status,
            summary_attempts: existing.summary_attempts,
            summary_version: existing.summary_version,
            summary_source_hash: existing.summary_source_hash,
            content_hash: existing.content_hash,
            needs_embed: existing.needs_embed,
          },
        ],
        activeMatterIds: ['known'],
        archivedMatterIds: [],
        orphanStampAllowed: true,
        orphanFallback: ORPHAN_FALLBACK,
      },
    )

    const saved = await proposals.get('ljusdal-2161', 'known')
    assert.equal(saved.votes, 11)
    for (const field of [
      'description',
      'summary',
      'files',
      'classification_summary',
      'public_summary',
      'summary_status',
      'summary_status_reason',
      'summary_attempts',
      'summary_version',
      'summary_source_hash',
      'content_hash',
      'amne',
      'embedding',
      'needs_embed',
    ]) {
      assert.deepEqual(saved[field], existing[field], field)
    }
  })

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
        orphanFallback: ORPHAN_FALLBACK,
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
        orphanFallback: ORPHAN_FALLBACK,
      },
    )

    const orphan = await proposals.get('ljusdal-2161', 'orphan')
    assert.equal(orphan.voting_active, false)
    assert.equal(orphan.standardized_decision, 'Ej längre listad')
    assert.equal(orphan.raw_decision, 'Ej längre listad')
    assert.equal('progress_num' in orphan, false)
  })

  it('overwrites leftover Röstning pågår with Ej längre listad', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'orphan',
        voting_active: true,
        standardized_decision: 'Röstning pågår',
        votes: 42,
      },
    ])

    await adminSync(
      { proposals },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: [],
        orphanStampAllowed: true,
        orphanFallback: ORPHAN_FALLBACK,
      },
    )

    const orphan = await proposals.get('ljusdal-2161', 'orphan')
    assert.equal(orphan.standardized_decision, 'Ej längre listad')
    assert.equal(orphan.raw_decision, 'Ej längre listad')
    // The orphan patch is narrow: it writes Status and the sentinel, and
    // leaves every source-owned column the Kommun published alone (ADR 0002).
    assert.equal(orphan.votes, 42)
  })

  it('skips orphan stamp when not allowed but still deactivates', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'orphan',
        voting_active: true,
        raw_decision: null,
        standardized_decision: null,
        votes: 42,
      },
    ])

    await adminSync(
      { proposals },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: [],
        orphanStampAllowed: false,
        orphanFallback: ORPHAN_FALLBACK,
      },
    )

    const orphan = await proposals.get('ljusdal-2161', 'orphan')
    assert.equal(orphan.voting_active, false)
    assert.equal(orphan.raw_decision, null)
    assert.equal(orphan.standardized_decision, null)
    assert.equal(orphan.votes, 42)
  })

  it('does not orphan-stamp a matter that appears in the payload outside the active set', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'archived-hit',
        voting_active: true,
        raw_decision: 'Beslutad',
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
          },
        ],
        activeMatterIds: [],
        orphanStampAllowed: true,
        orphanFallback: ORPHAN_FALLBACK,
      },
    )

    const row = await proposals.get('ljusdal-2161', 'archived-hit')
    assert.equal(row.voting_active, false)
    assert.equal(row.raw_decision, 'Beslutad')
    assert.notEqual(row.raw_decision, 'Ej längre listad')
  })

  it('does not orphan-stamp a matter that is archived per the client but has no row in the payload', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'archived-no-row',
        voting_active: true,
        raw_decision: 'Bifallen',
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
        orphanFallback: ORPHAN_FALLBACK,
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
        orphanFallback: ORPHAN_FALLBACK,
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
        orphanFallback: ORPHAN_FALLBACK,
      },
    )

    const row = await proposals.get('ljusdal-2161', 'no-base')
    assert.equal(row.rostlank, null)
  })

  it('does not treat payload voting_active alone as the active set', async () => {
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
        orphanFallback: ORPHAN_FALLBACK,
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
