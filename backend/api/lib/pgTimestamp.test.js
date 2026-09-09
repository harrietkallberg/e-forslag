import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { jsonTimestampFromDate, toJsonTimestamp } from './pgTimestamp.js'

/**
 * Every expectation here is a real pair, taken from the migrated corpus by
 * selecting `col` and `to_json(col)::text` from `proposals_public` on Neon.
 * The left side is what Postgres puts on the wire; the right side is what
 * PostgREST put in the response body, and therefore what the frontend has
 * been parsing all along.
 */
describe('toJsonTimestamp', () => {
  it('matches what PostgREST sent for a date-only end_date', () => {
    assert.equal(
      toJsonTimestamp('2021-07-10 00:00:00+00'),
      '2021-07-10T00:00:00+00:00',
    )
  })

  it('keeps the microseconds a JS Date would have thrown away', () => {
    assert.equal(
      toJsonTimestamp('2026-01-23 20:29:13.232409+00'),
      '2026-01-23T20:29:13.232409+00:00',
    )
    assert.equal(
      toJsonTimestamp('2026-08-02 10:11:08.146707+00'),
      '2026-08-02T10:11:08.146707+00:00',
    )
  })

  it('never emits the Z form a JS Date serialises to', () => {
    const serialized = toJsonTimestamp('2026-01-23 20:29:13.232409+00')
    assert.equal(serialized.endsWith('Z'), false)
    assert.notEqual(serialized, new Date('2026-01-23T20:29:13.232Z').toISOString())
  })

  it('expands a bare-hour offset to the full ±HH:MM Postgres JSON uses', () => {
    assert.equal(
      toJsonTimestamp('2026-01-23 20:29:13+02'),
      '2026-01-23T20:29:13+02:00',
    )
    assert.equal(
      toJsonTimestamp('2026-01-23 20:29:13-05'),
      '2026-01-23T20:29:13-05:00',
    )
  })

  it('leaves an offset that already carries minutes alone', () => {
    assert.equal(
      toJsonTimestamp('2026-01-23 20:29:13+05:30'),
      '2026-01-23T20:29:13+05:30',
    )
  })

  it('handles a timestamp with no offset at all (timestamp, not timestamptz)', () => {
    assert.equal(
      toJsonTimestamp('2026-01-23 20:29:13.5'),
      '2026-01-23T20:29:13.5',
    )
  })

  it('passes the infinities through, as Postgres JSON does', () => {
    assert.equal(toJsonTimestamp('infinity'), 'infinity')
    assert.equal(toJsonTimestamp('-infinity'), '-infinity')
  })

  it('leaves NULL as null so the column stays nullable in the payload', () => {
    assert.equal(toJsonTimestamp(null), null)
  })
})

describe('jsonTimestampFromDate', () => {
  it('renders a derived instant the way a column of the same type is rendered', () => {
    assert.equal(
      jsonTimestampFromDate(new Date('2026-09-22T12:00:00.000Z')),
      '2026-09-22T12:00:00+00:00',
    )
  })

  it('never emits the Z form, so one payload cannot carry two spellings', () => {
    const derived = jsonTimestampFromDate(new Date('2026-09-22T12:00:00.000Z'))
    assert.equal(derived.endsWith('Z'), false)
    assert.equal(derived, toJsonTimestamp('2026-09-22 12:00:00+00'))
  })

  it('keeps a fractional part Postgres would keep, and drops one it would trim', () => {
    // Postgres stores microseconds and trims an all-zero fraction, so `.000`
    // is not written at all while `.232` is written as `.232`.
    assert.equal(
      jsonTimestampFromDate(new Date('2026-01-23T20:29:13.232Z')),
      '2026-01-23T20:29:13.232+00:00',
    )
    assert.equal(
      jsonTimestampFromDate(new Date('2026-01-23T20:29:13.000Z')),
      '2026-01-23T20:29:13+00:00',
    )
  })
})
