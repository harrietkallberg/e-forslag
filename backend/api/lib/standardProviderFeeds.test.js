import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { deriveStandardProviderFeeds } from './standardProviderFeeds.js'

describe('deriveStandardProviderFeeds', () => {
  it('derives active and archived feeds from base_url and service id', () => {
    assert.deepEqual(
      deriveStandardProviderFeeds(
        'https://sjalvservice.gavle.se/forslag/',
        '1274',
      ),
      {
        base_url: 'https://sjalvservice.gavle.se/forslag/',
        active_url: 'https://sjalvservice.gavle.se/forslag/activedata/1274',
        archived_url: 'https://sjalvservice.gavle.se/forslag/archiveddata/1274',
      },
    )
  })
})
