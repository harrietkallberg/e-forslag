import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  STAGING_MAX_AGE_MS,
  hasStagedMirror,
  isStagingExpired,
  stagingAgeHours,
  stagingCutoff,
  toStagingFields,
  wasAnslutenBeforeStaging,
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
      staged_prior_in_system: null,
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

  it('says when the staging ends, and when it has', () => {
    const row = staged('2026-09-09T12:00:00.000Z')
    assert.equal(toStagingFields(row, NOW).staging_expires_at, '2026-09-23T12:00:00+00:00')

    const lastMoment = new Date(NOW.getTime() + STAGING_MAX_AGE_MS)
    assert.equal(isStagingExpired(row, lastMoment), false)
    assert.equal(isStagingExpired(row, new Date(lastMoment.getTime() + 1)), true)
  })

  it('spells the expiry the way Postgres spells staged_at, not the way a Date does', () => {
    // One payload carried `staged_at: ...+00:00` next to
    // `staging_expires_at: ...000Z`. Same kind of instant, two spellings, and
    // a client forced to parse both.
    const fields = toStagingFields(staged('2026-09-08T12:00:00+00:00'), NOW)
    assert.equal(fields.staging_expires_at, '2026-09-22T12:00:00+00:00')
    assert.equal(fields.staging_expires_at.endsWith('Z'), false)
  })

  it('expires against exactly the cutoff the SQL sweep selects on', () => {
    // `listStagedBefore` asks Postgres for `staged_at < cutoff`. If this
    // predicate and that one ever drift, a staging is expired by one caller
    // and alive to the other.
    const cutoff = stagingCutoff(NOW)
    const alive = staged(new Date(cutoff.getTime()).toISOString())
    const dead = staged(new Date(cutoff.getTime() - 1).toISOString())
    assert.equal(isStagingExpired(alive, NOW), false)
    assert.equal(isStagingExpired(dead, NOW), true)
  })

  it('remembers whether the Kommun was Ansluten when the staging opened', () => {
    // This is what stops expiry deleting a live Kommun's Förslag.
    assert.equal(wasAnslutenBeforeStaging({ staged_prior_in_system: true }), true)
    assert.equal(wasAnslutenBeforeStaging({ staged_prior_in_system: false }), false)
    assert.equal(wasAnslutenBeforeStaging({ staged_prior_in_system: null }), false)
    assert.equal(wasAnslutenBeforeStaging({}), false)
  })
})
