import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  ENRICHMENT_PATCH_COLUMNS,
  PROPOSAL_WRITE_COLUMNS,
  buildProposalsUpsert,
  splitProposalPatch,
} from './proposalWrite.js'

describe('PROPOSAL_WRITE_COLUMNS', () => {
  it('carries only source- and ingest-owned columns (ADR 0008)', () => {
    for (const derived of [
      'amne',
      'embedding',
      'needs_embed',
      'content_hash',
      'classification_summary',
      'public_summary',
      'summary_status',
      'summary_version',
      'summary_source_hash',
      'summary_attempts',
      'summary_status_reason',
      'delisted_at',
      'last_seen_in_active_feed_at',
    ]) {
      assert.equal(
        PROPOSAL_WRITE_COLUMNS.includes(derived),
        false,
        `${derived} is derived and the sync must not be able to write it`,
      )
    }
  })

  it('carries no column the new schema dropped', () => {
    assert.equal(PROPOSAL_WRITE_COLUMNS.includes('standardized_decision'), false)
    assert.equal(PROPOSAL_WRITE_COLUMNS.includes('progress_num'), false)
  })

  it('leaves updated_at to the database trigger', () => {
    assert.equal(PROPOSAL_WRITE_COLUMNS.includes('updated_at'), false)
  })
})

describe('buildProposalsUpsert', () => {
  it('upserts on the natural key and returns matter_id per row', () => {
    const { text, values } = buildProposalsUpsert('ljusdal-2161', [
      { matter_id: 'a', title: 'A', votes: 1 },
      { matter_id: 'b', title: 'B', votes: 2 },
    ])
    assert.match(text, /INSERT INTO proposals/)
    assert.match(text, /ON CONFLICT \(municipality_safe_name, matter_id\)/)
    assert.match(text, /RETURNING matter_id/)
    assert.match(text, /title = EXCLUDED\.title/)
    assert.match(text, /votes = EXCLUDED\.votes/)
    assert.deepEqual(values, ['ljusdal-2161', 'a', 'A', 1, 'b', 'B', 2])
  })

  it('never writes a column the payload did not carry', () => {
    const { text } = buildProposalsUpsert('ljusdal-2161', [
      { matter_id: 'a', votes: 1 },
    ])
    assert.equal(text.includes('title'), false)
    assert.equal(text.includes('summary'), false)
  })

  it('drops derived and dropped columns the ETL may still send', () => {
    const { text, values } = buildProposalsUpsert('ljusdal-2161', [
      {
        matter_id: 'a',
        votes: 1,
        standardized_decision: 'Röstning pågår',
        progress_num: 2,
        public_summary: 'generated',
        embedding: [0.1],
      },
    ])
    assert.equal(text.includes('standardized_decision'), false)
    assert.equal(text.includes('progress_num'), false)
    assert.equal(text.includes('public_summary'), false)
    assert.equal(text.includes('embedding'), false)
    assert.deepEqual(values, ['ljusdal-2161', 'a', 1])
  })

  it('serialises jsonb columns rather than letting pg build a Postgres array', () => {
    const files = [{ name: 'a.pdf', storage_url: 'https://example.se/a.pdf' }]
    const { values } = buildProposalsUpsert('ljusdal-2161', [
      { matter_id: 'a', files },
    ])
    assert.equal(values[2], JSON.stringify(files))
  })

  it('still returns the row when the payload carries only the key', () => {
    const { text } = buildProposalsUpsert('ljusdal-2161', [{ matter_id: 'a' }])
    assert.match(text, /DO UPDATE SET matter_id = EXCLUDED\.matter_id/)
    assert.match(text, /RETURNING matter_id/)
  })

  it('refuses a mixed-column batch instead of null-filling the gaps', () => {
    assert.throws(
      () =>
        buildProposalsUpsert('ljusdal-2161', [
          { matter_id: 'a', title: 'A', summary: 'kept' },
          { matter_id: 'b', title: 'B' },
        ]),
      /same columns/,
    )
  })

  it('returns null for an empty batch', () => {
    assert.equal(buildProposalsUpsert('ljusdal-2161', []), null)
  })

  it('rejects a row with no matter_id', () => {
    assert.throws(
      () => buildProposalsUpsert('ljusdal-2161', [{ title: 'A' }]),
      /matter_id/,
    )
  })
})

describe('splitProposalPatch', () => {
  it('routes source-owned fields to proposals', () => {
    const split = splitProposalPatch({ voting_active: false, rostlank: 'https://x/1' })
    assert.deepEqual(split.proposals, { voting_active: false, rostlank: 'https://x/1' })
    assert.deepEqual(split.enrichment, {})
  })

  it('routes delisting to proposal_enrichment (ADR 0008)', () => {
    const at = '2026-09-09T00:00:00.000Z'
    const split = splitProposalPatch({ raw_decision: 'Ej längre listad', delisted_at: at })
    assert.deepEqual(split.proposals, { raw_decision: 'Ej längre listad' })
    assert.deepEqual(split.enrichment, { delisted_at: at })
  })

  it('refuses a field that belongs to neither table', () => {
    assert.throws(
      () => splitProposalPatch({ standardized_decision: 'Ej längre listad' }),
      /standardized_decision/,
    )
    assert.throws(() => splitProposalPatch({ progress_num: 4 }), /progress_num/)
  })

  it('names the enrichment columns the API may write', () => {
    assert.deepEqual(
      [...ENRICHMENT_PATCH_COLUMNS].sort(),
      ['delisted_at', 'last_seen_in_active_feed_at'],
    )
  })
})
