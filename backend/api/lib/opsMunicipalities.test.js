import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  createFailedSecretLimiter,
  createMemoryOpsMunicipalitiesStore,
  listOpsMunicipalities,
  opsLimiterClientKey,
} from './opsMunicipalities.js'

const ADMIN_SECRET = 'correct-secret-32-chars-minimum!'
const FALUN = {
  municipality_code: 2080,
  safe_name: 'falun-2080',
  proper_name: 'Falun',
  in_system: true,
  base_url: 'https://sjalvservice.falun.se/forslag/',
  active_url: 'https://sjalvservice.falun.se/forslag/activedata/99',
  archived_url: 'https://sjalvservice.falun.se/forslag/archiveddata/99',
  coordinates: 'M0 0',
}

function trackingStore(seed) {
  const inner = createMemoryOpsMunicipalitiesStore(seed)
  let listed = false
  return {
    listed: () => listed,
    async listAll() {
      listed = true
      return inner.listAll()
    },
  }
}

describe('listOpsMunicipalities', () => {
  it('rejects a missing secret without listing kommuner', async () => {
    const municipalities = trackingStore([FALUN])

    const result = await listOpsMunicipalities(
      { adminSecret: ADMIN_SECRET, municipalities },
      { providedSecret: null },
    )

    assert.equal(result.status, 401)
    assert.equal(municipalities.listed(), false)
    const body = JSON.stringify(result.body)
    assert.equal(body.includes('Falun'), false)
    assert.equal(body.includes('sjalvservice.falun.se'), false)
  })

  it('rejects a wrong secret without listing kommuner', async () => {
    const municipalities = trackingStore([FALUN])

    const result = await listOpsMunicipalities(
      { adminSecret: ADMIN_SECRET, municipalities },
      { providedSecret: 'wrong-secret' },
    )

    assert.equal(result.status, 401)
    assert.equal(municipalities.listed(), false)
    const body = JSON.stringify(result.body)
    assert.equal(body.includes('Falun'), false)
    assert.equal(body.includes('sjalvservice.falun.se'), false)
  })

  it('fails closed when the server has no ADMIN_SECRET', async () => {
    const municipalities = trackingStore([FALUN])

    const result = await listOpsMunicipalities(
      { adminSecret: null, municipalities },
      { providedSecret: 'anything' },
    )

    assert.equal(result.status, 500)
    assert.equal(municipalities.listed(), false)
    const body = JSON.stringify(result.body)
    assert.equal(body.includes('Falun'), false)
  })

  it('lists kommuner with feed URLs when the secret matches', async () => {
    const malmo = {
      municipality_code: 1280,
      safe_name: 'malmo-1280',
      proper_name: 'Malmö',
      in_system: false,
      base_url: null,
      active_url: null,
      archived_url: null,
    }
    const municipalities = trackingStore([FALUN, malmo])

    const result = await listOpsMunicipalities(
      { adminSecret: ADMIN_SECRET, municipalities },
      { providedSecret: ADMIN_SECRET },
    )

    assert.equal(result.status, 200)
    assert.equal(municipalities.listed(), true)
    assert.deepEqual(result.body, [
      {
        municipality_code: 2080,
        safe_name: 'falun-2080',
        proper_name: 'Falun',
        in_system: true,
        base_url: 'https://sjalvservice.falun.se/forslag/',
        active_url: 'https://sjalvservice.falun.se/forslag/activedata/99',
        archived_url: 'https://sjalvservice.falun.se/forslag/archiveddata/99',
        staged_at: null,
        staged_synced_at: null,
        staging_age_hours: null,
        staging_expires_at: null,
        staged_prior_in_system: null,
        voting_threshold: null,
        voting_threshold_manually_verified: false,
      },
      {
        municipality_code: 1280,
        safe_name: 'malmo-1280',
        proper_name: 'Malmö',
        in_system: false,
        base_url: null,
        active_url: null,
        archived_url: null,
        staged_at: null,
        staged_synced_at: null,
        staging_age_hours: null,
        staging_expires_at: null,
        staged_prior_in_system: null,
        voting_threshold: null,
        voting_threshold_manually_verified: false,
      },
    ])
  })

  it('shows a staged Kommun with the age of its staging (ADR 0010)', async () => {
    // Not-Ansluten alone cannot tell an attempt started last night from one
    // abandoned a fortnight ago. The age is that difference.
    const municipalities = trackingStore([
      { ...FALUN, in_system: false, staged_at: '2026-09-08T12:00:00+00:00' },
    ])

    const result = await listOpsMunicipalities(
      { adminSecret: ADMIN_SECRET, municipalities },
      { providedSecret: ADMIN_SECRET, now: new Date('2026-09-09T12:00:00.000Z') },
    )

    assert.equal(result.body[0].in_system, false)
    assert.equal(result.body[0].staged_at, '2026-09-08T12:00:00+00:00')
    assert.equal(result.body[0].staging_age_hours, 24)
    // The same spelling as staged_at above: both are timestamptz as Postgres
    // renders one, not one column form and one JS Date form in one payload.
    assert.equal(result.body[0].staging_expires_at, '2026-09-22T12:00:00+00:00')
  })

  it('ends expired stagings before reading the list, and only behind the gate', async () => {
    // The listing has to be true when the operator reads it, and the sweep
    // that makes it true writes — so it must never run for a caller the gate
    // would have turned away.
    const municipalities = trackingStore([FALUN])
    const swept = []
    const deps = {
      adminSecret: ADMIN_SECRET,
      municipalities,
      expireStagings: async (now) => {
        assert.equal(municipalities.listed(), false, 'sweep runs before the read')
        swept.push(now)
      },
    }

    assert.equal((await listOpsMunicipalities(deps, { providedSecret: 'wrong' })).status, 401)
    assert.deepEqual(swept, [], 'a rejected caller never triggers a write')

    const now = new Date('2026-09-09T12:00:00.000Z')
    const ok = await listOpsMunicipalities(deps, { providedSecret: ADMIN_SECRET, now })
    assert.equal(ok.status, 200)
    assert.deepEqual(swept, [now], 'the sweep is given the request\'s own now')
  })

  it('counts a failed guess once per request (ADR: one gate per request)', async () => {
    // The route used to gate the sweep and then call this function, which
    // gated again. Two gates, one guess: the limiter saw it twice.
    const municipalities = trackingStore([FALUN])
    let failures = 0
    const limiter = {
      isLimited: () => false,
      recordFailure: () => { failures += 1 },
    }

    await listOpsMunicipalities(
      { adminSecret: ADMIN_SECRET, municipalities, limiter },
      { providedSecret: 'wrong', clientKey: '10.0.0.1' },
    )

    assert.equal(failures, 1)
  })

  it('fails closed when ADMIN_SECRET is shorter than 32 characters', async () => {
    const municipalities = trackingStore([FALUN])

    const result = await listOpsMunicipalities(
      { adminSecret: 'correct-secret', municipalities },
      { providedSecret: 'correct-secret' },
    )

    assert.equal(result.status, 500)
    assert.equal(municipalities.listed(), false)
    const body = JSON.stringify(result.body)
    assert.equal(body.includes('Falun'), false)
  })

  it('stops further secret guesses from a client after five failures', async () => {
    const municipalities = trackingStore([FALUN])
    const limiter = createFailedSecretLimiter({
      maxFailures: 5,
      windowMs: 60_000,
      now: () => 0,
    })
    const deps = { adminSecret: ADMIN_SECRET, municipalities, limiter }
    const input = { providedSecret: 'wrong-secret', clientKey: '203.0.113.10' }

    for (let i = 0; i < 5; i += 1) {
      const failed = await listOpsMunicipalities(deps, input)
      assert.equal(failed.status, 401)
    }

    const limited = await listOpsMunicipalities(deps, input)
    assert.equal(limited.status, 429)
    assert.equal(municipalities.listed(), false)
    const body = JSON.stringify(limited.body)
    assert.equal(body.includes('Falun'), false)
    assert.equal(body.includes('sjalvservice.falun.se'), false)
  })

  it('lets a client try again after the failure window ends', async () => {
    const municipalities = trackingStore([FALUN])
    let nowMs = 0
    const limiter = createFailedSecretLimiter({
      maxFailures: 2,
      windowMs: 1_000,
      now: () => nowMs,
    })
    const deps = { adminSecret: ADMIN_SECRET, municipalities, limiter }
    const input = { providedSecret: 'wrong-secret', clientKey: '203.0.113.10' }

    assert.equal((await listOpsMunicipalities(deps, input)).status, 401)
    assert.equal((await listOpsMunicipalities(deps, input)).status, 401)
    assert.equal((await listOpsMunicipalities(deps, input)).status, 429)

    nowMs = 1_000
    assert.equal((await listOpsMunicipalities(deps, input)).status, 401)
  })

  it('still lists kommuner for the correct secret after a client is limited', async () => {
    const municipalities = trackingStore([FALUN])
    const limiter = createFailedSecretLimiter({
      maxFailures: 2,
      windowMs: 60_000,
      now: () => 0,
    })
    const deps = { adminSecret: ADMIN_SECRET, municipalities, limiter }
    const failed = { providedSecret: 'wrong-secret', clientKey: '192.0.2.10' }

    assert.equal((await listOpsMunicipalities(deps, failed)).status, 401)
    assert.equal((await listOpsMunicipalities(deps, failed)).status, 401)
    assert.equal((await listOpsMunicipalities(deps, failed)).status, 429)

    const ok = await listOpsMunicipalities(deps, {
      providedSecret: ADMIN_SECRET,
      clientKey: '192.0.2.10',
    })
    assert.equal(ok.status, 200)
    assert.equal(municipalities.listed(), true)
    assert.equal(ok.body[0].proper_name, 'Falun')
  })
})

describe('opsLimiterClientKey', () => {
  it('uses the TCP peer and ignores a forwarded address', () => {
    assert.equal(
      opsLimiterClientKey({
        ip: '203.0.113.99',
        socket: { remoteAddress: '192.0.2.10' },
      }),
      '192.0.2.10',
    )
  })

  it('falls back to a shared bucket when the peer is missing', () => {
    assert.equal(opsLimiterClientKey({ ip: '203.0.113.99' }), 'unknown')
  })
})
