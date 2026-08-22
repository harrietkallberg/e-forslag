import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { connectKommun, createMemoryConnectKommunStore } from './connectKommun.js'

const ADMIN_SECRET = 'correct-secret-32-chars-minimum!'
const MALMO = {
  municipality_code: 1280,
  safe_name: 'malmo-1280',
  proper_name: 'Malmö',
  in_system: false,
  base_url: null,
  active_url: null,
  archived_url: null,
  voting_threshold: null,
  voting_threshold_manually_verified: false,
}

describe('connectKommun', () => {
  it('keeps a Kommun non-Ansluten when sync fails but persists feed URLs', async () => {
    const store = createMemoryConnectKommunStore([MALMO])
    const sync = {
      async run() {
        throw new Error('feed unreachable')
      },
    }

    const result = await connectKommun(
      { adminSecret: ADMIN_SECRET, store, sync },
      {
        providedSecret: ADMIN_SECRET,
        safeName: 'malmo-1280',
        baseUrl: 'https://sjalvservice.malmo.se/forslag/',
        serviceId: '42',
      },
    )

    assert.equal(result.status, 200)
    assert.equal(result.body.in_system, false)
    assert.match(result.body.sync_error, /feed unreachable/)
    assert.equal(
      result.body.active_url,
      'https://sjalvservice.malmo.se/forslag/activedata/42',
    )
    const saved = await store.findBySafeName('malmo-1280')
    assert.equal(saved.in_system, false)
    assert.equal(
      saved.active_url,
      'https://sjalvservice.malmo.se/forslag/activedata/42',
    )
  })

  it('persists configurable standard-provider feed paths', async () => {
    const store = createMemoryConnectKommunStore([MALMO])
    const result = await connectKommun(
      { adminSecret: ADMIN_SECRET, store, sync: { async run() {} } },
      {
        providedSecret: ADMIN_SECRET,
        safeName: 'malmo-1280',
        baseUrl: 'https://sjalvservice.malmo.se/forslag/',
        serviceId: '42',
        activeFeedPath: 'feeds/activeproposaldata',
        archivedFeedPath: '/feeds/archivedproposaldata/',
      },
    )

    assert.equal(result.status, 200)
    assert.equal(result.body.active_url, 'https://sjalvservice.malmo.se/forslag/feeds/activeproposaldata/42')
    assert.equal(result.body.archived_url, 'https://sjalvservice.malmo.se/forslag/feeds/archivedproposaldata/42')
  })

  it('rejects unsafe feed paths before persisting or syncing', async () => {
    const store = createMemoryConnectKommunStore([MALMO])
    let synced = false
    const result = await connectKommun(
      { adminSecret: ADMIN_SECRET, store, sync: { async run() { synced = true } } },
      {
        providedSecret: ADMIN_SECRET,
        safeName: 'malmo-1280',
        baseUrl: 'https://sjalvservice.malmo.se/forslag/',
        serviceId: '42',
        activeFeedPath: '../activedata',
      },
    )

    assert.equal(result.status, 400)
    assert.equal(synced, false)
    assert.equal((await store.findBySafeName('malmo-1280')).active_url, null)
  })

  it('makes a staged Kommun Ansluten after a successful sync', async () => {
    const store = createMemoryConnectKommunStore([MALMO])
    store.seedArchivedProposals('malmo-1280', [
      { standardized_decision: 'Utreds ej, för få röster', votes: 39 },
      { standardized_decision: 'Utredning pågår', votes: 40 },
    ])
    const sync = { async run() {} }

    const result = await connectKommun(
      { adminSecret: ADMIN_SECRET, store, sync },
      {
        providedSecret: ADMIN_SECRET,
        safeName: 'malmo-1280',
        baseUrl: 'https://sjalvservice.malmo.se/forslag/',
        serviceId: '42',
      },
    )

    assert.equal(result.status, 200)
    assert.equal(result.body.in_system, true)
    assert.equal(result.body.threshold_inference, 'success')
    assert.equal(result.body.voting_threshold, 40)
    assert.equal(result.body.voting_threshold_manually_verified, false)
  })

  it('allows retry after a failed sync once feeds are staged', async () => {
    const store = createMemoryConnectKommunStore([
      {
        ...MALMO,
        base_url: 'https://sjalvservice.malmo.se/forslag/',
        active_url: 'https://sjalvservice.malmo.se/forslag/activedata/42',
        archived_url: 'https://sjalvservice.malmo.se/forslag/archiveddata/42',
      },
    ])
    store.seedArchivedProposals('malmo-1280', [
      { standardized_decision: 'Utreds ej, för få röster', votes: 19 },
      { standardized_decision: 'Beslut fattat', votes: 20 },
    ])
    let attempts = 0
    const sync = {
      async run() {
        attempts += 1
        if (attempts === 1) throw new Error('temporary outage')
      },
    }

    const failed = await connectKommun(
      { adminSecret: ADMIN_SECRET, store, sync },
      {
        providedSecret: ADMIN_SECRET,
        safeName: 'malmo-1280',
        baseUrl: 'https://sjalvservice.malmo.se/forslag/',
        serviceId: '42',
      },
    )
    assert.equal(failed.body.in_system, false)
    assert.match(failed.body.sync_error, /temporary outage/)

    const ok = await connectKommun(
      { adminSecret: ADMIN_SECRET, store, sync },
      {
        providedSecret: ADMIN_SECRET,
        safeName: 'malmo-1280',
        baseUrl: 'https://sjalvservice.malmo.se/forslag/',
        serviceId: '42',
      },
    )
    assert.equal(ok.body.in_system, true)
    assert.equal(attempts, 2)
  })

  it('rejects odd providers such as Göteborg', async () => {
    const store = createMemoryConnectKommunStore([
      {
        municipality_code: 1480,
        safe_name: 'goteborg-1480',
        proper_name: 'Göteborg',
        in_system: false,
        base_url: null,
        active_url: null,
        archived_url: null,
        voting_threshold: null,
        voting_threshold_manually_verified: false,
      },
    ])

    const result = await connectKommun(
      { adminSecret: ADMIN_SECRET, store, sync: { async run() {} } },
      {
        providedSecret: ADMIN_SECRET,
        safeName: 'goteborg-1480',
        baseUrl: 'https://example.se/forslag/',
        serviceId: '1',
      },
    )

    assert.equal(result.status, 400)
    assert.match(result.body.error, /not supported/i)
  })

  it('rejects legacy Göteborg safe_name goteborg as an odd provider (#41)', async () => {
    const store = createMemoryConnectKommunStore([
      {
        municipality_code: 1480,
        safe_name: 'goteborg',
        proper_name: 'Göteborg',
        in_system: true,
      },
    ])

    const result = await connectKommun(
      { adminSecret: ADMIN_SECRET, store, sync: { async run() {} } },
      {
        providedSecret: ADMIN_SECRET,
        safeName: 'goteborg',
        baseUrl: 'https://example.se/forslag/',
        serviceId: '1',
      },
    )

    assert.equal(result.status, 400)
    assert.match(result.body.error, /not supported/i)
  })

  it('persists an operator-verified threshold when no archived Förslag exist', async () => {
    const store = createMemoryConnectKommunStore([MALMO])

    const result = await connectKommun(
      { adminSecret: ADMIN_SECRET, store, sync: { async run() {} } },
      {
        providedSecret: ADMIN_SECRET,
        safeName: 'malmo-1280',
        baseUrl: 'https://sjalvservice.malmo.se/forslag/',
        serviceId: '42',
        manualVotingThreshold: 25,
        votingThresholdManuallyVerified: true,
      },
    )

    assert.equal(result.body.in_system, true)
    assert.equal('threshold_inference' in result.body, false)
    assert.equal(result.body.voting_threshold, 25)
    assert.equal(result.body.voting_threshold_manually_verified, true)
    const saved = await store.findBySafeName('malmo-1280')
    assert.equal(saved.voting_threshold, 25)
    assert.equal(saved.voting_threshold_manually_verified, true)
  })

  it('takes an already-Ansluten Kommun off Ansluten when reconfiguration sync fails', async () => {
    const store = createMemoryConnectKommunStore([
      {
        ...MALMO,
        in_system: true,
        base_url: 'https://sjalvservice.malmo.se/forslag/',
        active_url: 'https://sjalvservice.malmo.se/forslag/activedata/42',
        archived_url: 'https://sjalvservice.malmo.se/forslag/archiveddata/42',
      },
    ])
    const sync = {
      async run() {
        throw new Error('replacement feeds unreachable')
      },
    }

    const result = await connectKommun(
      { adminSecret: ADMIN_SECRET, store, sync },
      {
        providedSecret: ADMIN_SECRET,
        safeName: 'malmo-1280',
        baseUrl: 'https://sjalvservice.malmo.se/forslag/',
        serviceId: '99',
      },
    )

    assert.equal(result.status, 200)
    assert.equal(result.body.in_system, false)
    assert.match(result.body.sync_error, /replacement feeds unreachable/)
    assert.equal(
      result.body.active_url,
      'https://sjalvservice.malmo.se/forslag/activedata/99',
    )
    const saved = await store.findBySafeName('malmo-1280')
    assert.equal(saved.in_system, false)
    assert.equal(
      saved.active_url,
      'https://sjalvservice.malmo.se/forslag/activedata/99',
    )
  })

  it('persists an operator-verified threshold when inference fails', async () => {
    const store = createMemoryConnectKommunStore([MALMO])
    store.seedArchivedProposals('malmo-1280', [
      { standardized_decision: 'Utreds ej, för få röster', votes: 10 },
      { standardized_decision: 'Utredning pågår', votes: 50 },
    ])

    const result = await connectKommun(
      { adminSecret: ADMIN_SECRET, store, sync: { async run() {} } },
      {
        providedSecret: ADMIN_SECRET,
        safeName: 'malmo-1280',
        baseUrl: 'https://sjalvservice.malmo.se/forslag/',
        serviceId: '42',
        manualVotingThreshold: 25,
        votingThresholdManuallyVerified: true,
      },
    )

    assert.equal(result.body.threshold_inference, 'fail')
    assert.equal(result.body.voting_threshold, 25)
    assert.equal(result.body.voting_threshold_manually_verified, true)
  })

  it('skips threshold inference until archived Förslag exist', async () => {
    const store = createMemoryConnectKommunStore([MALMO])
    const sync = { async run() {} }

    const result = await connectKommun(
      { adminSecret: ADMIN_SECRET, store, sync },
      {
        providedSecret: ADMIN_SECRET,
        safeName: 'malmo-1280',
        baseUrl: 'https://sjalvservice.malmo.se/forslag/',
        serviceId: '42',
      },
    )

    assert.equal(result.body.in_system, true)
    assert.equal('threshold_inference' in result.body, false)
  })
})
