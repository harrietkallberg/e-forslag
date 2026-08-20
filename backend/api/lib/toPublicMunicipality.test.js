import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { deriveLamnalank, toPublicMunicipality } from './toPublicMunicipality.js'

describe('deriveLamnalank', () => {
  it('forms Lämnalänk from host before /forslag/ and the feed service id', () => {
    assert.equal(
      deriveLamnalank({
        active_url: 'https://sjalvservice.gavle.se/forslag/activedata/1274',
        archived_url: 'https://sjalvservice.gavle.se/forslag/archiveddata/1274',
      }),
      'https://sjalvservice.gavle.se/oversikt/overview/1274',
    )
  })

  it('returns null when feeds are missing or not the standard pattern', () => {
    assert.equal(deriveLamnalank({}), null)
    assert.equal(deriveLamnalank({ active_url: 'https://odd.example/portal' }), null)
  })
})

describe('toPublicMunicipality', () => {
  const row = {
    municipality_code: 2180,
    in_system: true,
    proper_name: 'Gävle',
    safe_name: 'gavle-2180',
    coordinates: 'M0 0',
    active_url: 'https://sjalvservice.gavle.se/forslag/activedata/1274',
    archived_url: 'https://sjalvservice.gavle.se/forslag/archiveddata/1274',
  }

  it('exposes derived Lämnalänk for leave-proposal and Omföreslå CTAs', () => {
    const pub = toPublicMunicipality(row)
    assert.equal(pub.lamnalank, 'https://sjalvservice.gavle.se/oversikt/overview/1274')
  })

  it('does not expose scrape feed URLs', () => {
    const pub = toPublicMunicipality(row)
    assert.equal('active_url' in pub, false)
    assert.equal('archived_url' in pub, false)
    assert.equal(Object.values(pub).includes(row.active_url), false)
    assert.equal(Object.values(pub).includes(row.archived_url), false)
  })

  it('publishes Göteborg as goteborg-1480 even if the row still says goteborg (#41)', () => {
    const pub = toPublicMunicipality({
      municipality_code: 1480,
      in_system: true,
      proper_name: 'Göteborg',
      safe_name: 'goteborg',
      coordinates: 'M0 0',
    })
    assert.equal(pub.safe_name, 'goteborg-1480')
    assert.equal(pub.proper_name, 'Göteborg')
  })
})
