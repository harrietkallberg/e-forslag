import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  STAGING_MAX_AGE_MS,
  confirmKommun,
  createMemoryConnectKommunStore,
  expireStagedKommuner,
  stageKommun,
} from './connectKommun.js'

const ADMIN_SECRET = 'correct-secret-32-chars-minimum!'
const NOW = new Date('2026-09-09T12:00:00.000Z')
const MALMO = {
  municipality_code: 1280,
  safe_name: 'malmo-1280',
  proper_name: 'Malmö',
  in_system: false,
  base_url: null,
  active_url: null,
  archived_url: null,
  staged_at: null,
  staged_synced_at: null,
  staged_prior_in_system: null,
  voting_threshold: null,
  voting_threshold_manually_verified: false,
}
const HISTORY = [
  { standardized_decision: 'Utreds ej, för få röster', votes: 12 },
  { standardized_decision: 'Utreds ej, för få röster', votes: 39 },
  { standardized_decision: 'Utredning pågår', votes: 40 },
  { standardized_decision: 'Beslut fattat', votes: 55 },
]

const FEEDS = { baseUrl: 'https://sjalvservice.malmo.se/forslag/', serviceId: '42' }
/** Malmö as it looks once an operator has already connected it. */
const ANSLUTEN_MALMO = { ...MALMO, in_system: true, base_url: FEEDS.baseUrl }
const okSync = { async run() {} }
const failingSync = {
  async run() {
    throw new Error('feed unreachable')
  },
}

function deps(store, sync = okSync) {
  return { adminSecret: ADMIN_SECRET, store, sync }
}
function stageInput(extra = {}) {
  return { providedSecret: ADMIN_SECRET, safeName: 'malmo-1280', ...FEEDS, now: NOW, ...extra }
}

describe('stageKommun', () => {
  it('mirrors the Förslag and leaves the Kommun staged, never Ansluten', async () => {
    const store = createMemoryConnectKommunStore([MALMO])
    store.seedHistory('malmo-1280', HISTORY)

    const result = await stageKommun(deps(store), stageInput())

    assert.equal(result.status, 200)
    assert.equal(result.body.in_system, false)
    assert.equal(result.body.staged_at, NOW.toISOString())
    assert.equal(result.body.staged_synced_at, NOW.toISOString())
    assert.equal(result.body.staging_age_hours, 0)
    assert.equal(
      result.body.active_url,
      'https://sjalvservice.malmo.se/forslag/activedata/42',
    )
    const saved = await store.findBySafeName('malmo-1280')
    assert.equal(saved.in_system, false)
  })

  it('returns the Tröskel estimate without saving it', async () => {
    const store = createMemoryConnectKommunStore([MALMO])
    store.seedHistory('malmo-1280', HISTORY)

    const result = await stageKommun(deps(store), stageInput())

    assert.deepEqual(result.body.troskel_estimate, {
      troskel: 40,
      confidence: 1,
      agreed: 4,
      considered: 4,
      likely_changed: false,
    })
    assert.equal(
      result.body.troskel_estimate_reason,
      null,
      'one shape: the reason field is present and null when there is an estimate',
    )
    assert.equal(result.body.voting_threshold, null)
    assert.equal(result.body.voting_threshold_manually_verified, false)

    const saved = await store.findBySafeName('malmo-1280')
    assert.equal(saved.voting_threshold, null, 'an estimate nobody approved is never saved')
    assert.equal(saved.voting_threshold_manually_verified, false)
  })

  it('says why it has no estimate rather than inventing one', async () => {
    const store = createMemoryConnectKommunStore([MALMO])

    const result = await stageKommun(deps(store), stageInput())

    assert.equal(result.body.troskel_estimate, null)
    assert.equal(result.body.troskel_estimate_reason, 'no_history')
  })

  it('answers in one shape whether or not there is an estimate', async () => {
    // Three exits used to answer in three shapes — with a reason, without a
    // reason, and with neither — so a caller had to tell `undefined` from
    // `null` to know which it had.
    const withEstimate = createMemoryConnectKommunStore([MALMO])
    withEstimate.seedHistory('malmo-1280', HISTORY)
    const noHistory = createMemoryConnectKommunStore([MALMO])
    const syncFailed = createMemoryConnectKommunStore([MALMO])

    const bodies = [
      (await stageKommun(deps(withEstimate), stageInput())).body,
      (await stageKommun(deps(noHistory), stageInput())).body,
      (await stageKommun(deps(syncFailed, failingSync), stageInput())).body,
    ]

    for (const body of bodies) {
      assert.ok('troskel_estimate' in body)
      assert.ok('troskel_estimate_reason' in body)
      assert.equal(
        body.troskel_estimate === null,
        body.troskel_estimate_reason !== null,
        'exactly one of the two is present',
      )
    }
    assert.equal(bodies[1].troskel_estimate_reason, 'no_history')
    assert.equal(bodies[2].troskel_estimate_reason, 'sync_failed')
  })

  it('keeps the feed URLs and the staging when the sync fails', async () => {
    const store = createMemoryConnectKommunStore([MALMO])

    const result = await stageKommun(deps(store, failingSync), stageInput())

    assert.equal(result.status, 200)
    assert.equal(result.body.in_system, false)
    assert.match(result.body.sync_error, /feed unreachable/)
    assert.equal(result.body.troskel_estimate, null)
    const saved = await store.findBySafeName('malmo-1280')
    assert.equal(
      saved.active_url,
      'https://sjalvservice.malmo.se/forslag/activedata/42',
    )
    assert.equal(saved.staged_at, NOW.toISOString())
  })

  it('leaves the staging clock where a first attempt started it', async () => {
    const store = createMemoryConnectKommunStore([MALMO])
    let attempts = 0
    const flaky = {
      async run() {
        attempts += 1
        if (attempts === 1) throw new Error('temporary outage')
      },
    }

    const failed = await stageKommun(deps(store, flaky), stageInput())
    assert.match(failed.body.sync_error, /temporary outage/)

    const later = new Date(NOW.getTime() + 36 * 60 * 60 * 1000)
    const retried = await stageKommun(deps(store, flaky), stageInput({ now: later }))

    assert.equal(retried.body.staged_at, NOW.toISOString())
    assert.equal(retried.body.staging_age_hours, 36)
    assert.equal(retried.body.in_system, false)
    assert.equal(attempts, 2)
  })

  it('leaves an already-Ansluten Kommun Ansluten when its restaging syncs', async () => {
    // Editing a live Kommun's feed URL must not take it off every visitor
    // surface. The sync succeeded: it is the same Kommun, serving the same
    // Förslag, from feeds we have just proved we can read.
    const store = createMemoryConnectKommunStore([ANSLUTEN_MALMO])

    const result = await stageKommun(deps(store), stageInput({ serviceId: '99' }))

    assert.equal(result.body.in_system, true)
    assert.equal(result.body.staged_at, NOW.toISOString())
    assert.equal(result.body.staged_prior_in_system, true)
    assert.equal(
      result.body.active_url,
      'https://sjalvservice.malmo.se/forslag/activedata/99',
    )
    assert.equal((await store.findBySafeName('malmo-1280')).in_system, true)
  })

  it('takes an already-Ansluten Kommun off Ansluten when its sync fails (ADR 0006)', async () => {
    const store = createMemoryConnectKommunStore([ANSLUTEN_MALMO])

    const result = await stageKommun(deps(store, failingSync), stageInput({ serviceId: '99' }))

    assert.equal(result.body.in_system, false)
    assert.match(result.body.sync_error, /feed unreachable/)
    assert.equal(
      result.body.staged_prior_in_system,
      true,
      'the row still remembers it was Ansluten, so expiry knows not to delete',
    )
  })

  it('puts a Kommun back on Ansluten once a later sync succeeds (ADR 0006)', async () => {
    const store = createMemoryConnectKommunStore([ANSLUTEN_MALMO])
    let attempts = 0
    const flaky = {
      async run() {
        attempts += 1
        if (attempts === 1) throw new Error('temporary outage')
      },
    }

    await stageKommun(deps(store, flaky), stageInput())
    assert.equal((await store.findBySafeName('malmo-1280')).in_system, false)

    const retried = await stageKommun(deps(store, flaky), stageInput())

    assert.equal(retried.body.in_system, true)
    assert.equal(retried.body.staged_prior_in_system, true)
  })

  it('records what the Kommun was before staging, once, not on every retry', async () => {
    // On the second attempt `in_system` has already been pulled down by the
    // first attempt's failure. Reading it again would record `false` for a
    // Kommun that was live, and expiry would then delete its Förslag.
    const store = createMemoryConnectKommunStore([ANSLUTEN_MALMO])

    await stageKommun(deps(store, failingSync), stageInput())
    await stageKommun(deps(store, failingSync), stageInput())

    assert.equal((await store.findBySafeName('malmo-1280')).staged_prior_in_system, true)
  })

  it('never publishes a Kommun nobody has confirmed, however well the sync goes', async () => {
    const store = createMemoryConnectKommunStore([MALMO])
    store.seedHistory('malmo-1280', HISTORY)

    const result = await stageKommun(deps(store), stageInput())

    assert.equal(result.body.in_system, false)
    assert.equal(result.body.staged_prior_in_system, false)
    assert.equal((await store.findBySafeName('malmo-1280')).in_system, false)
  })

  it('rejects unsafe feed paths before persisting or syncing', async () => {
    const store = createMemoryConnectKommunStore([MALMO])
    let synced = false
    const result = await stageKommun(
      deps(store, { async run() { synced = true } }),
      stageInput({ activeFeedPath: '../activedata' }),
    )

    assert.equal(result.status, 400)
    assert.equal(synced, false)
    const saved = await store.findBySafeName('malmo-1280')
    assert.equal(saved.active_url, null)
    assert.equal(saved.staged_at, null)
  })

  it('rejects odd providers such as Göteborg', async () => {
    const store = createMemoryConnectKommunStore([
      { ...MALMO, municipality_code: 1480, safe_name: 'goteborg-1480', proper_name: 'Göteborg' },
    ])

    const result = await stageKommun(deps(store), stageInput({ safeName: 'goteborg-1480' }))

    assert.equal(result.status, 400)
    assert.match(result.body.error, /not supported/i)
  })

  it('rejects a wrong ADMIN_SECRET before touching anything', async () => {
    const store = createMemoryConnectKommunStore([MALMO])

    const result = await stageKommun(deps(store), stageInput({ providedSecret: 'nope' }))

    assert.equal(result.status, 401)
    assert.equal((await store.findBySafeName('malmo-1280')).staged_at, null)
  })
})

describe('confirmKommun', () => {
  async function staged() {
    const store = createMemoryConnectKommunStore([MALMO])
    store.seedHistory('malmo-1280', HISTORY)
    await stageKommun(deps(store), stageInput())
    return store
  }
  function confirmInput(extra = {}) {
    return {
      providedSecret: ADMIN_SECRET,
      safeName: 'malmo-1280',
      troskel: 40,
      now: NOW,
      ...extra,
    }
  }

  it('saves the Tröskel as operator-verified and flips Ansluten', async () => {
    const store = await staged()

    const result = await confirmKommun(deps(store), confirmInput())

    assert.equal(result.status, 200)
    assert.equal(result.body.in_system, true)
    assert.equal(result.body.voting_threshold, 40)
    assert.equal(result.body.voting_threshold_manually_verified, true)
    assert.equal(result.body.staged_at, null)

    const saved = await store.findBySafeName('malmo-1280')
    assert.equal(saved.in_system, true)
    assert.equal(saved.voting_threshold, 40)
    assert.equal(saved.voting_threshold_manually_verified, true)
    assert.equal(saved.staged_at, null, 'confirming ends the staging')
    assert.equal(saved.staged_synced_at, null)
  })

  it('saves an override, not only the number we estimated', async () => {
    const store = await staged()

    const result = await confirmKommun(deps(store), confirmInput({ troskel: 100 }))

    assert.equal(result.body.voting_threshold, 100)
    assert.equal(result.body.voting_threshold_manually_verified, true)
  })

  it('refuses without a Tröskel, because confirming is the operator saying it', async () => {
    const store = await staged()

    for (const troskel of [undefined, null, '', 0, -5, 'abc']) {
      const result = await confirmKommun(deps(store), confirmInput({ troskel }))
      assert.equal(result.status, 400, `troskel=${String(troskel)}`)
    }
    assert.equal((await store.findBySafeName('malmo-1280')).in_system, false)
  })

  it('says which mistake it was: none sent, or not a number of votes', async () => {
    // "You did not send one" and "what you sent is not a number of votes" are
    // different mistakes with different fixes, and an operator staring at a
    // rejected confirm deserves to be told which one they made.
    const store = await staged()

    for (const troskel of [undefined, null, '']) {
      const result = await confirmKommun(deps(store), confirmInput({ troskel }))
      assert.match(result.body.error, /required/i, `troskel=${String(troskel)}`)
      assert.equal(result.body.reason, 'troskel_missing', `troskel=${String(troskel)}`)
    }
    for (const troskel of [0, -5, 'abc', 2.5]) {
      const result = await confirmKommun(deps(store), confirmInput({ troskel }))
      assert.match(result.body.error, /whole number of votes/i, `troskel=${String(troskel)}`)
      assert.equal(result.body.reason, 'troskel_invalid', `troskel=${String(troskel)}`)
    }
  })

  it('refuses to make a Kommun Ansluten that was never staged', async () => {
    const store = createMemoryConnectKommunStore([MALMO])

    const result = await confirmKommun(deps(store), confirmInput())

    assert.equal(result.status, 409)
    assert.match(result.body.error, /not staged/i)
    // Named, not narrated: the ops page branches on this rather than on the
    // sentence beside it.
    assert.equal(result.body.reason, 'not_staged')
    assert.equal((await store.findBySafeName('malmo-1280')).in_system, false)
  })

  it('refuses an expired staging and discards it', async () => {
    const store = await staged()
    const tooLate = new Date(NOW.getTime() + STAGING_MAX_AGE_MS + 1)

    const result = await confirmKommun(deps(store), confirmInput({ now: tooLate }))

    assert.equal(result.status, 409)
    assert.match(result.body.error, /expired/i)
    assert.equal(result.body.reason, 'expired_discarded')
    const saved = await store.findBySafeName('malmo-1280')
    assert.equal(saved.in_system, false)
    assert.equal(saved.staged_at, null)
    assert.deepEqual(store.discardedStagings, ['malmo-1280'])
  })

  it('reverts rather than discards an expired restaging of a live Kommun', async () => {
    const store = createMemoryConnectKommunStore([ANSLUTEN_MALMO])
    store.seedHistory('malmo-1280', HISTORY)
    await stageKommun(deps(store), stageInput({ serviceId: '99' }))
    const tooLate = new Date(NOW.getTime() + STAGING_MAX_AGE_MS + 1)

    const result = await confirmKommun(deps(store), confirmInput({ now: tooLate }))

    assert.equal(result.status, 409)
    assert.match(result.body.error, /kept/i)
    // The opposite outcome of the test above, and it has its own name for
    // exactly that reason: this Kommun kept its Förslag.
    assert.equal(result.body.reason, 'expired_reverted')
    assert.deepEqual(store.discardedStagings, [], 'nothing was deleted')
    assert.deepEqual(store.revertedStagings, ['malmo-1280'])
    const saved = await store.findBySafeName('malmo-1280')
    assert.equal(saved.in_system, true)
    assert.equal(saved.staged_at, null)
    assert.equal((await store.listHistoryForTroskel('malmo-1280')).length, HISTORY.length)
  })

  it('refuses a staging whose sync never succeeded (ADR 0006)', async () => {
    // The whole point of staged connect is that a partial or failed sync
    // cannot flip Ansluten. Across two requests confirm cannot see what
    // stage's sync did, so the row has to carry it.
    const store = createMemoryConnectKommunStore([MALMO])
    const failed = await stageKommun(deps(store, failingSync), stageInput())
    assert.match(failed.body.sync_error, /feed unreachable/)
    assert.equal(failed.body.staged_synced_at, null)

    const result = await confirmKommun(deps(store), confirmInput())

    assert.equal(result.status, 409)
    assert.match(result.body.error, /no successful sync/i)
    assert.equal(result.body.reason, 'no_mirror')
    assert.equal((await store.findBySafeName('malmo-1280')).in_system, false)
  })

  it('confirms once a retry has mirrored the Förslag', async () => {
    const store = createMemoryConnectKommunStore([MALMO])
    store.seedHistory('malmo-1280', HISTORY)
    let attempts = 0
    const flaky = {
      async run() {
        attempts += 1
        if (attempts === 1) throw new Error('temporary outage')
      },
    }
    await stageKommun(deps(store, flaky), stageInput())
    const retried = await stageKommun(deps(store, flaky), stageInput())
    assert.equal(retried.body.staged_synced_at, NOW.toISOString())

    const result = await confirmKommun(deps(store), confirmInput())

    assert.equal(result.status, 200)
    assert.equal(result.body.in_system, true)
  })

  it('rejects a wrong ADMIN_SECRET', async () => {
    const store = await staged()

    const result = await confirmKommun(deps(store), confirmInput({ providedSecret: 'nope' }))

    assert.equal(result.status, 401)
    assert.equal((await store.findBySafeName('malmo-1280')).in_system, false)
  })
})

describe('expireStagedKommuner', () => {
  const tooLate = new Date(NOW.getTime() + STAGING_MAX_AGE_MS + 1)

  it('deletes the Förslag of a never-Ansluten Kommun nobody confirmed', async () => {
    const store = createMemoryConnectKommunStore([MALMO])
    store.seedHistory('malmo-1280', HISTORY)
    await stageKommun(deps(store), stageInput())

    const ended = await expireStagedKommuner({ store }, { now: tooLate })

    assert.deepEqual(ended, { discarded: ['malmo-1280'], reverted: [] })
    assert.deepEqual(store.discardedStagings, ['malmo-1280'])
    const saved = await store.findBySafeName('malmo-1280')
    assert.equal(saved.staged_at, null)
    assert.equal(saved.staged_prior_in_system, null)
    assert.equal(saved.in_system, false)
    assert.deepEqual(
      await store.listHistoryForTroskel('malmo-1280'),
      [],
      'a Kommun nobody connected loses Förslag that reached no visitor',
    )
    assert.equal(
      saved.active_url,
      'https://sjalvservice.malmo.se/forslag/activedata/42',
      'the feed URLs the operator typed survive, so re-staging is one request',
    )
  })

  it('reverts a Kommun that was Ansluten before staging, keeping its Förslag', async () => {
    // The path that made this PR unsafe: an operator edits a live Kommun's
    // feed URL, nobody confirms, and a fortnight later the sweep runs. It must
    // put the Kommun back, not empty it.
    const store = createMemoryConnectKommunStore([ANSLUTEN_MALMO])
    store.seedHistory('malmo-1280', HISTORY)
    await stageKommun(deps(store), stageInput({ serviceId: '99' }))

    const ended = await expireStagedKommuner({ store }, { now: tooLate })

    assert.deepEqual(ended, { discarded: [], reverted: ['malmo-1280'] })
    assert.deepEqual(store.discardedStagings, [], 'nothing was deleted')
    const saved = await store.findBySafeName('malmo-1280')
    assert.equal(saved.in_system, true, 'the Kommun is Ansluten again')
    assert.equal(saved.staged_at, null)
    assert.equal(saved.staged_prior_in_system, null)
    assert.equal(
      (await store.listHistoryForTroskel('malmo-1280')).length,
      HISTORY.length,
      'its Förslag are still there',
    )
  })

  it('reverts a live Kommun even when the staging that expired had failed to sync', async () => {
    // The worst shape of the same case: the edit broke the feeds, the Kommun
    // came off Ansluten as ADR 0006 requires, and then nobody came back. It is
    // still a Kommun with real Förslag.
    const store = createMemoryConnectKommunStore([ANSLUTEN_MALMO])
    store.seedHistory('malmo-1280', HISTORY)
    await stageKommun(deps(store, failingSync), stageInput({ serviceId: '99' }))
    assert.equal((await store.findBySafeName('malmo-1280')).in_system, false)

    const ended = await expireStagedKommuner({ store }, { now: tooLate })

    assert.deepEqual(ended, { discarded: [], reverted: ['malmo-1280'] })
    const saved = await store.findBySafeName('malmo-1280')
    assert.equal(saved.in_system, true)
    assert.equal((await store.listHistoryForTroskel('malmo-1280')).length, HISTORY.length)
  })

  it('leaves a staging that is still inside its window alone', async () => {
    const store = createMemoryConnectKommunStore([MALMO])
    await stageKommun(deps(store), stageInput())

    const ended = await expireStagedKommuner(
      { store },
      { now: new Date(NOW.getTime() + STAGING_MAX_AGE_MS - 1) },
    )

    assert.deepEqual(ended, { discarded: [], reverted: [] })
    assert.deepEqual(store.discardedStagings, [])
    assert.equal((await store.findBySafeName('malmo-1280')).staged_at, NOW.toISOString())
  })

  it('never touches an Ansluten Kommun with no staging open', async () => {
    const store = createMemoryConnectKommunStore([
      { ...MALMO, in_system: true, staged_at: null },
    ])

    const ended = await expireStagedKommuner(
      { store },
      { now: new Date(NOW.getTime() + 10 * STAGING_MAX_AGE_MS) },
    )

    assert.deepEqual(ended, { discarded: [], reverted: [] })
    assert.deepEqual(store.discardedStagings, [])
    assert.deepEqual(store.revertedStagings, [])
    assert.equal((await store.findBySafeName('malmo-1280')).in_system, true)
  })

  it('sorts each Kommun into the right ending in one sweep', async () => {
    const store = createMemoryConnectKommunStore([
      MALMO,
      { ...ANSLUTEN_MALMO, municipality_code: 1281, safe_name: 'lund-1281', proper_name: 'Lund' },
    ])
    await stageKommun(deps(store), stageInput())
    await stageKommun(deps(store), stageInput({ safeName: 'lund-1281' }))

    const ended = await expireStagedKommuner({ store }, { now: tooLate })

    assert.deepEqual(ended, { discarded: ['malmo-1280'], reverted: ['lund-1281'] })
    assert.equal((await store.findBySafeName('lund-1281')).in_system, true)
    assert.equal((await store.findBySafeName('malmo-1280')).in_system, false)
  })
})
