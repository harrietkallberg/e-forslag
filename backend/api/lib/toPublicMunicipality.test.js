import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { deriveLamnalank, toPublicMunicipality } from './toPublicMunicipality.js'

describe('deriveLamnalank', () => {
  it('forms Lämnalänk for a standard-provider custom active-feed path', () => {
    assert.equal(
      deriveLamnalank({
        active_url: 'https://sjalvservice.gavle.se/forslag/activeproposaldata/1274',
      }),
      'https://sjalvservice.gavle.se/oversikt/overview/1274',
    )
  })

  it('does not invent Lämnalänk from malformed standard-provider feed URLs', () => {
    assert.equal(
      deriveLamnalank({
        active_url: 'not-a-url/forslag/activeproposaldata/1274',
      }),
      null,
    )
  })

  it('does not invent Lämnalänk for unsupported URL protocols', () => {
    assert.equal(
      deriveLamnalank({
        active_url: 'ftp://sjalvservice.gavle.se/forslag/activeproposaldata/1274',
      }),
      null,
    )
  })

  it('does not invent Lämnalänk outside the expected standard-provider URL structure', () => {
    assert.equal(
      deriveLamnalank({
        active_url: 'https://odd.example/other/forslag/custom/1274',
      }),
      null,
    )
  })

  it('does not treat a bare proposal-path number as a configured service ID', () => {
    assert.equal(
      deriveLamnalank({
        active_url: 'https://sjalvservice.gavle.se/forslag/1274',
      }),
      null,
    )
  })

  it('does not invent Lämnalänk for custom paths containing traversal segments', () => {
    assert.equal(
      deriveLamnalank({
        active_url: 'https://sjalvservice.gavle.se/forslag/custom/../1274',
      }),
      null,
    )
    assert.equal(
      deriveLamnalank({
        active_url: 'https://sjalvservice.gavle.se/forslag/custom/../active/1274',
      }),
      null,
    )
    assert.equal(
      deriveLamnalank({
        active_url: 'https://sjalvservice.gavle.se/forslag/custom/%2e%2e/active/1274',
      }),
      null,
    )
  })

  it('does not invent Lämnalänk for feeds with queries or fragments', () => {
    assert.equal(
      deriveLamnalank({
        active_url: 'https://sjalvservice.gavle.se/forslag/custom/1274?other=42',
      }),
      null,
    )
  })

  it('forms Lämnalänk from host before /forslag/ and the feed service id', () => {
    assert.equal(
      deriveLamnalank({
        active_url: 'https://sjalvservice.gavle.se/forslag/activedata/1274',
        archived_url: 'https://sjalvservice.gavle.se/forslag/archiveddata/1274',
      }),
      'https://sjalvservice.gavle.se/oversikt/overview/1274',
    )
  })

  it('uses the final configured service ID for nested paths with unrelated numbers', () => {
    assert.equal(
      deriveLamnalank({
        active_url:
          'https://sjalvservice.gavle.se/forslag/feeds/2026/activeproposaldata/1274',
      }),
      'https://sjalvservice.gavle.se/oversikt/overview/1274',
    )
  })

  it('derives Lämnalänk from a default archived feed when no active feed is available', () => {
    assert.equal(
      deriveLamnalank({
        archived_url: 'https://sjalvservice.gavle.se/forslag/archiveddata/1274',
      }),
      'https://sjalvservice.gavle.se/oversikt/overview/1274',
    )
  })

  it('derives Lämnalänk from a nested custom archived feed when no active feed is available', () => {
    assert.equal(
      deriveLamnalank({
        archived_url:
          'https://sjalvservice.gavle.se/forslag/feeds/2026/archivedproposaldata/1274',
      }),
      'https://sjalvservice.gavle.se/oversikt/overview/1274',
    )
  })

  it('returns no invented link for missing, nonnumeric, or nonstandard service IDs', () => {
    for (const active_url of [
      'https://sjalvservice.gavle.se/forslag/activeproposaldata/',
      'https://sjalvservice.gavle.se/forslag/activeproposaldata/not-a-service-id',
      'https://odd.example/portal/activeproposaldata/1274',
      'https://sjalvservice.gavle.se/forslag/custom/1274#unexpected',
    ]) {
      assert.equal(deriveLamnalank({ active_url }), null, active_url)
    }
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

  for (const { description, feeds } of [
    {
      description: 'a validated custom active-feed path',
      feeds: {
        active_url: 'https://sjalvservice.gavle.se/forslag/activeproposaldata/1274',
        archived_url: null,
      },
    },
    {
      description: 'a nested custom active-feed path containing unrelated numbers',
      feeds: {
        active_url:
          'https://sjalvservice.gavle.se/forslag/feeds/2026/activeproposaldata/1274',
        archived_url: null,
      },
    },
    {
      description: 'a default archived feed without an active feed',
      feeds: {
        active_url: null,
        archived_url: 'https://sjalvservice.gavle.se/forslag/archiveddata/1274',
      },
    },
    {
      description: 'a nested custom archived feed without an active feed',
      feeds: {
        active_url: null,
        archived_url:
          'https://sjalvservice.gavle.se/forslag/feeds/2026/archivedproposaldata/1274',
      },
    },
  ]) {
    it(`preserves the public municipality response contract for ${description}`, () => {
      assert.deepEqual(toPublicMunicipality({ ...row, ...feeds }), {
        municipality_code: 2180,
        in_system: true,
        proper_name: 'Gävle',
        safe_name: 'gavle-2180',
        path: 'M0 0',
        lamnalank: 'https://sjalvservice.gavle.se/oversikt/overview/1274',
      })
    })
  }

  it('keeps the public Lämnalänk null for unsupported municipality integrations', () => {
    const unsupported = toPublicMunicipality({
      ...row,
      active_url: 'https://odd.example/portal/custom/1274',
      archived_url: null,
    })

    assert.equal(unsupported.lamnalank, null)
    assert.equal('active_url' in unsupported, false)
    assert.equal('archived_url' in unsupported, false)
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
