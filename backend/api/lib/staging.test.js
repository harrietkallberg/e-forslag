import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  STAGING_MAX_AGE_MS,
  hasStagedMirror,
  isStagingExpired,
  stagingAgeHours,
  toStagingFields,
} from './staging.js'

const NOW = new Date('2026-09-09T12:00:00.000Z')
const staged = (stagedAt) => ({ staged_at: stagedAt })

describe('staging age', () => {
  it('reads nothing from a Kommun with no staging open', () => {
    assert.deepEqual(toStagingFields({ in_system: true, staged_at: null }, NOW), {
      staged_at: null,
      staged_synced_at: null,
      staging_age_hours: null,
      staging_expires_at: null,
    })
    assert.equal(isStagingExpired({ staged_at: null }, NOW), false)
  })

  it('ages an open staging in whole hours', () => {
    assert.equal(stagingAgeHours(staged('2026-09-09T12:00:00.000Z'), NOW), 0)
    assert.equal(stagingAgeHours(staged('2026-09-09T10:59:00.000Z'), NOW), 1)
    assert.equal(stagingAgeHours(staged('2026-09-01T12:00:00.000Z'), NOW), 192)
  })

  it('reads the Postgres timestamp form the API keeps on the wire', () => {
    // pgTimestamp.js pins timestamptz to `2026-09-09T10:00:00+00:00`, not the
    // `Z` form a JS Date serialises to.
    assert.equal(stagingAgeHours(staged('2026-09-09T10:00:00+00:00'), NOW), 2)
  })

  it('knows whether the staging has a mirror behind it (ADR 0006)', () => {
    assert.equal(hasStagedMirror(staged('2026-09-09T12:00:00.000Z')), false)
    assert.equal(
      hasStagedMirror({
        staged_at: '2026-09-09T12:00:00.000Z',
        staged_synced_at: '2026-09-09T12:01:00.000Z',
      }),
      true,
    )
  })

  it('says when the staging is discarded, and when it has been', () => {
    const row = staged('2026-09-09T12:00:00.000Z')
    assert.equal(toStagingFields(row, NOW).staging_expires_at, '2026-09-23T12:00:00.000Z')

    const lastMoment = new Date(NOW.getTime() + STAGING_MAX_AGE_MS)
    assert.equal(isStagingExpired(row, lastMoment), false)
    assert.equal(isStagingExpired(row, new Date(lastMoment.getTime() + 1)), true)
  })
})
