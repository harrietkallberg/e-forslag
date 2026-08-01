import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { votingActiveOnly } from './proposalsListFilter.js'

describe('proposalsListFilter', () => {
  it('defaults to Aktiva only', () => {
    assert.equal(votingActiveOnly({}), true)
    assert.equal(votingActiveOnly({ municipality_safe_name: 'stockholm' }), true)
  })

  it('includes Avslutade when include_avslutade is requested', () => {
    assert.equal(votingActiveOnly({ include_avslutade: 'true' }), false)
    assert.equal(votingActiveOnly({ include_avslutade: true }), false)
  })
})
