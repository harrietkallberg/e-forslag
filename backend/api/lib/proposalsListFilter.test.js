import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  applyVisitorVisibleFilter,
  visitorVisibleRows,
  votingActiveOnly,
} from './proposalsListFilter.js'

describe('proposalsListFilter', () => {
  it('defaults to Aktiva only', () => {
    assert.equal(votingActiveOnly({}), true)
    assert.equal(votingActiveOnly({ municipality_safe_name: 'falun' }), true)
  })

  it('includes Avslutade when include_avslutade is requested', () => {
    assert.equal(votingActiveOnly({ include_avslutade: 'true' }), false)
    assert.equal(votingActiveOnly({ include_avslutade: true }), false)
  })

  it('omits Avvisat utan publicering from visitor surfaces', () => {
    const visible = visitorVisibleRows([
      { matter_id: 'keep', standardized_decision: 'Beslut fattat' },
      { matter_id: 'hidden', standardized_decision: 'Avvisat utan publicering' },
    ])
    assert.deepEqual(
      visible.map((row) => row.matter_id),
      ['keep'],
    )
  })

  it('omits Ej längre listad from visitor surfaces', () => {
    const visible = visitorVisibleRows([
      { matter_id: 'keep', standardized_decision: 'Utredning pågår' },
      { matter_id: 'hidden', standardized_decision: 'Ej längre listad' },
    ])
    assert.deepEqual(
      visible.map((row) => row.matter_id),
      ['keep'],
    )
  })

  it('keeps Förslag with no Status', () => {
    const visible = visitorVisibleRows([
      { matter_id: 'keep', standardized_decision: null },
    ])
    assert.deepEqual(
      visible.map((row) => row.matter_id),
      ['keep'],
    )
  })

  it('excludes omitted Status in SQL before limit, without dropping null Status', () => {
    const calls = []
    const query = {
      or(filter) {
        calls.push(filter)
        return this
      },
      limit(n) {
        this.n = n
        return this
      },
    }
    const limited = applyVisitorVisibleFilter(query).limit(10)
    assert.equal(calls.length, 1)
    assert.match(calls[0], /standardized_decision\.is\.null/)
    assert.match(calls[0], /"Avvisat utan publicering"/)
    assert.match(calls[0], /"Ej längre listad"/)
    assert.match(calls[0], /standardized_decision\.not\.in\./)
    assert.equal(limited.n, 10)
  })
})
