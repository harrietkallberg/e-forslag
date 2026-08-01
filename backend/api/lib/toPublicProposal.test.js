import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { toPublicProposal } from './toPublicProposal.js'

describe('toPublicProposal', () => {
  const row = {
    id: 'p1',
    municipality_safe_name: 'falun',
    matter_id: '1234',
    title: 'Fler cykelbanor längs Åsgatan',
    votes: 12,
    voting_active: true,
    standardized_decision: null,
    rostlank: 'https://sjalvservice.falun.se/forslag/show/1234',
  }

  it('exposes Röstlänk for the Rösta CTA', () => {
    const pub = toPublicProposal(row)
    assert.equal(pub.rostlank, 'https://sjalvservice.falun.se/forslag/show/1234')
  })

  it('exposes null Röstlänk when the stored link is missing', () => {
    const { rostlank: _ignored, ...without } = row
    const pub = toPublicProposal(without)
    assert.equal(pub.rostlank, null)
  })
})
