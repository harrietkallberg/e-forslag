import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { adminSync, createMemoryProposalsStore } from './adminSync.js'

const AT = new Date('2026-09-09T12:00:00.000Z')
const now = () => AT

describe('admin-sync reconcile', () => {
  it('separates mixed-column bulk rows so Förslag keep columns the payload omits', async () => {
    const original = {
      municipality_safe_name: 'ljusdal-2161',
      matter_id: 'known',
      title: 'Known proposal',
      votes: 3,
      voting_active: true,
      description: 'Previously fetched description',
      summary: 'Previously fetched source summary',
    }
    const proposals = createMemoryProposalsStore([original])
    const memoryUpsert = proposals.upsert
    // A bulk upsert can only carry one column list; the rows in a batch have
    // to agree on it, or the ones that omit a column get it nulled out.
    proposals.upsert = async (municipalitySafeName, rows) => {
      const columns = new Set(rows.flatMap((row) => Object.keys(row)))
      const paddedRows = rows.map((row) =>
        Object.fromEntries([...columns].map((column) => [column, row[column] ?? null])),
      )
      return memoryUpsert(municipalitySafeName, paddedRows)
    }

    await adminSync(
      { proposals, now },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [
          {
            matter_id: 'known',
            title: 'Known proposal',
            votes: 11,
            voting_active: true,
            description: original.description,
            summary: original.summary,
          },
          {
            matter_id: 'changed',
            title: 'Successfully changed proposal',
            votes: 4,
            voting_active: true,
            description: 'Newly fetched description',
          },
        ],
        activeMatterIds: ['known', 'changed'],
        archivedMatterIds: [],
        orphanStampAllowed: true,
      },
    )

    const saved = await proposals.get('ljusdal-2161', 'known')
    assert.equal(saved.votes, 11)
    assert.equal(saved.summary, original.summary)
  })

  it('cannot write derived columns, whatever the payload carries (ADR 0008)', async () => {
    const existing = {
      municipality_safe_name: 'ljusdal-2161',
      matter_id: 'known',
      title: 'Known proposal',
      votes: 3,
      voting_active: true,
      // Derived state, owned by proposal_enrichment.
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
      { proposals, now },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [
          {
            matter_id: 'known',
            title: 'Known proposal',
            votes: 11,
            voting_active: true,
            // The ETL may still send these while Phase 1b is in flight.
            classification_summary: null,
            public_summary: null,
            summary_status: 'pending',
            amne: null,
            embedding: null,
            needs_embed: true,
          },
        ],
        activeMatterIds: ['known'],
        archivedMatterIds: [],
        orphanStampAllowed: true,
      },
    )

    const saved = await proposals.get('ljusdal-2161', 'known')
    assert.equal(saved.votes, 11)
    for (const field of [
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
      },
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'still-active',
        voting_active: true,
        rostlank: 'https://sjalvservice.example.se/forslag/show/still-active',
      },
    ])

    await adminSync(
      { proposals, now },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [
          {
            matter_id: 'still-active',
            voting_active: true,
            rostlank: 'https://sjalvservice.example.se/forslag/show/still-active',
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

  it('delists an orphan when orphan stamp allowed', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'orphan',
        voting_active: true,
        standardized_decision: 'Röstning pågår',
        rostlank: 'https://sjalvservice.example.se/forslag/show/orphan',
      },
    ])

    await adminSync(
      { proposals, now },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: [],
        orphanStampAllowed: true,
      },
    )

    const orphan = await proposals.get('ljusdal-2161', 'orphan')
    assert.equal(orphan.voting_active, false)
    assert.equal(orphan.delisted_at, AT.toISOString())
    // ADR 0002's sentinel is not written any more: `raw_decision` is
    // source-owned and the Kommun never published this label.
    assert.equal('raw_decision' in orphan, false)
  })

  it('leaves a leftover Avslutat Status listed', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'decided',
        voting_active: true,
        raw_decision: 'Bifallen',
        standardized_decision: 'Beslut fattat',
        votes: 42,
      },
    ])

    await adminSync(
      { proposals, now },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: [],
        orphanStampAllowed: true,
      },
    )

    const row = await proposals.get('ljusdal-2161', 'decided')
    assert.equal(row.voting_active, false)
    assert.equal('delisted_at' in row, false)
    // The orphan patch is narrow: it never touches a source-owned column the
    // Kommun published (ADR 0002).
    assert.equal(row.raw_decision, 'Bifallen')
    assert.equal(row.votes, 42)
  })

  it('still deactivates and backfills a Förslag whose Status it cannot read', async () => {
    // Its raw label is unmapped, so proposals_public withholds the row and
    // the reconcile sees visitor_visible: false. ADR 0011 needs voting_active
    // cleared anyway, and Röstlänk is write-once (ADR 0008), so this is the
    // only chance to backfill it.
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'unmapped',
        voting_active: true,
        raw_decision: 'Arkiverad - Bereds ej',
        standardized_decision: null,
        visitor_visible: false,
        rostlank: null,
      },
    ])

    await adminSync(
      { proposals, now },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: [],
        orphanStampAllowed: true,
        baseUrl: 'https://sjalvservice.example.se/forslag/',
      },
    )

    const row = await proposals.get('ljusdal-2161', 'unmapped')
    assert.equal(row.voting_active, false)
    assert.equal(
      row.rostlank,
      'https://sjalvservice.example.se/forslag/show/unmapped',
    )
    // But it is not delisted: we cannot read what the Kommun's label meant,
    // and delisted_at would outlive an operator mapping it later.
    assert.equal('delisted_at' in row, false)
    assert.equal(row.raw_decision, 'Arkiverad - Bereds ej')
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
      { proposals, now },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: [],
        orphanStampAllowed: false,
      },
    )

    const orphan = await proposals.get('ljusdal-2161', 'orphan')
    assert.equal(orphan.voting_active, false)
    assert.equal(orphan.raw_decision, null)
    assert.equal('delisted_at' in orphan, false)
    assert.equal(orphan.votes, 42)
  })

  it('does not delist a matter that appears in the payload outside the active set', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'archived-hit',
        voting_active: true,
        raw_decision: 'Beslutad',
      },
    ])

    await adminSync(
      { proposals, now },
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
      },
    )

    const row = await proposals.get('ljusdal-2161', 'archived-hit')
    assert.equal(row.voting_active, false)
    assert.equal(row.raw_decision, 'Beslutad')
    assert.equal('delisted_at' in row, false)
  })

  it('does not delist a matter that is archived per the client but has no row in the payload', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'archived-no-row',
        voting_active: true,
        raw_decision: 'Bifallen',
      },
    ])

    await adminSync(
      { proposals, now },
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
    assert.equal('delisted_at' in row, false)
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
      { proposals, now },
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
      { proposals, now },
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
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'stale',
        voting_active: true,
        rostlank: 'https://sjalvservice.example.se/forslag/show/stale',
      },
    ])

    await adminSync(
      { proposals, now },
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
    assert.equal(stale.delisted_at, AT.toISOString())
    assert.equal(payloadFlag.voting_active, false)
    assert.equal('delisted_at' in payloadFlag, false)
    assert.equal(explicit.voting_active, true)
  })
})

// The four rules delisting has to keep, mirrored from the Python reconcile in
// etl/load/reconcile.py — the two paths write the same database and a rule
// that holds on only one of them is not a rule.
describe('admin-sync delisting is a maintained determination', () => {
  it('stamps last_seen_in_active_feed_at for every Förslag in the active feed', async () => {
    const proposals = createMemoryProposalsStore([
      { municipality_safe_name: 'ljusdal-2161', matter_id: 'listed', voting_active: true },
      { municipality_safe_name: 'ljusdal-2161', matter_id: 'gone', voting_active: true },
    ])

    await adminSync(
      { proposals, now },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: ['listed'],
        orphanStampAllowed: true,
      },
    )

    const listed = await proposals.get('ljusdal-2161', 'listed')
    const gone = await proposals.get('ljusdal-2161', 'gone')
    assert.equal(listed.last_seen_in_active_feed_at, AT.toISOString())
    // Absence is not an observation: a Förslag that left the feed keeps the
    // last moment we could actually see it.
    assert.equal('last_seen_in_active_feed_at' in gone, false)
  })

  it('clears delisted_at when a Förslag is back in the active feed', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'returned',
        voting_active: false,
        delisted_at: '2026-01-01T00:00:00.000Z',
      },
    ])

    await adminSync(
      { proposals, now },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: ['returned'],
        orphanStampAllowed: true,
      },
    )

    const row = await proposals.get('ljusdal-2161', 'returned')
    assert.equal(row.delisted_at, null)
  })

  it('clears delisted_at when a Förslag is back in the archived feed', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'returned',
        voting_active: false,
        delisted_at: '2026-01-01T00:00:00.000Z',
      },
    ])

    await adminSync(
      { proposals, now },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: [],
        archivedMatterIds: ['returned'],
        orphanStampAllowed: true,
      },
    )

    const row = await proposals.get('ljusdal-2161', 'returned')
    assert.equal(row.delisted_at, null)
  })

  it('leaves a still-absent Förslag delisted', async () => {
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'still-gone',
        voting_active: false,
        delisted_at: '2026-01-01T00:00:00.000Z',
        standardized_decision: 'Ej längre listad',
        visitor_visible: false,
      },
    ])

    await adminSync(
      { proposals, now },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: [],
        orphanStampAllowed: true,
      },
    )

    const row = await proposals.get('ljusdal-2161', 'still-gone')
    assert.equal(row.delisted_at, '2026-01-01T00:00:00.000Z')
  })

  it('does not relist on a failed archived fetch, which only narrows the evidence', async () => {
    // orphanStampAllowed: false is what a softened archived failure looks
    // like. It must not be readable as "the archive did not list it", nor as
    // "the archive listed it" — nothing is known, so nothing changes.
    const proposals = createMemoryProposalsStore([
      {
        municipality_safe_name: 'ljusdal-2161',
        matter_id: 'unknown',
        voting_active: false,
        delisted_at: '2026-01-01T00:00:00.000Z',
      },
    ])

    await adminSync(
      { proposals, now },
      {
        municipalitySafeName: 'ljusdal-2161',
        rows: [],
        activeMatterIds: [],
        orphanStampAllowed: false,
      },
    )

    const row = await proposals.get('ljusdal-2161', 'unknown')
    assert.equal(row.delisted_at, '2026-01-01T00:00:00.000Z')
  })
})
