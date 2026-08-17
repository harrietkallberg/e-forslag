import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { inferVotingThreshold } from './inferVotingThreshold.js'

describe('inferVotingThreshold', () => {
  it('persists the ÷5 bar when too-few-votes max and passed min are adjacent', () => {
    const result = inferVotingThreshold([
      { standardized_decision: 'Utreds ej, för få röster', votes: 39 },
      { standardized_decision: 'Utreds ej, för få röster', votes: 12 },
      { standardized_decision: 'Utredning pågår', votes: 40 },
      { standardized_decision: 'Beslut fattat', votes: 55 },
    ])

    assert.deepEqual(result, { ok: true, threshold: 40 })
  })

  it('fails when bounds are not adjacent', () => {
    const result = inferVotingThreshold([
      { standardized_decision: 'Utreds ej, för få röster', votes: 10 },
      { standardized_decision: 'Utredning pågår', votes: 50 },
    ])

    assert.equal(result.ok, false)
    assert.equal(result.reason, 'bounds_not_adjacent')
  })
})
