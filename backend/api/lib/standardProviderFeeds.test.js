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
  it('derives feeds from nested relative paths and normalizes slashes', () => {
    assert.deepEqual(
      deriveStandardProviderFeeds('https://example.se/forslag', '42', {
        activePath: '/feeds/activeproposaldata/',
        archivedPath: 'feeds/archivedproposaldata',
      }),
      {
        base_url: 'https://example.se/forslag/',
        active_url: 'https://example.se/forslag/feeds/activeproposaldata/42',
        archived_url: 'https://example.se/forslag/feeds/archivedproposaldata/42',
      },
    )
  })

  for (const invalid of ['https://evil.example/data', '//evil.example/data', '../data', 'data?x=1', 'data#part']) {
    it(`rejects invalid relative feed path: ${invalid}`, () => {
      assert.throws(
        () => deriveStandardProviderFeeds('https://example.se/forslag', '42', {
          activePath: invalid,
        }),
        /feed path/i,
      )
    })
  }
})
