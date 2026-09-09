/**
 * The ops payload contract, generated from the real builders (ADR 0012).
 *
 * `contracts/ops-payload.generated.json` is the one place the shape of every
 * `/api/admin/municipalities` response body is written down. This test builds
 * that file by calling the same functions the routes call — never by hand —
 * and fails when what they produce and what is committed have drifted apart.
 * `frontend/src/lib/opsPayloadContract.test.ts` then asserts the frontend's
 * types accept the committed file.
 *
 * That is a deliberate two-step. Renaming a field here reddens this test
 * first; regenerating the fixture reddens the frontend one, at the moment of
 * the rename rather than at the next hand-audit. The whole Neon migration
 * renamed four ops fields and added three with nothing going red anywhere,
 * because the frontend's types were consistent with themselves and its tests
 * mocked the API.
 *
 * To regenerate after a deliberate change:
 *
 *     UPDATE_OPS_CONTRACT=1 node --test api/lib/opsPayloadContract.test.js
 *
 * This pins *shape*, not values. A backend returning the right fields with
 * wrong numbers still passes here; correctness stays with each side's own
 * tests. In particular the timestamps are whatever the in-memory store hands
 * back, so `staged_synced_at` is spelled the way a JS `Date` serialises and
 * `staged_at` the way Postgres does; production reads both out of columns
 * through `pgTimestamp.js` and spells them alike. Read the fixture for its
 * keys and its types, not for its strings.
 */

import assert from 'node:assert/strict'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, it } from 'node:test'

import {
  CONFIRM_REFUSAL_REASONS,
  confirmKommun,
  confirmRefusal,
  createMemoryConnectKommunStore,
  stageKommun,
} from './connectKommun.js'
import { toOpsMunicipality, withUnmappedDecisions } from './opsMunicipalities.js'
import { jsonTimestampFromDate } from './pgTimestamp.js'

const CONTRACT_PATH = join(
  dirname(fileURLToPath(import.meta.url)),
  '../../../contracts/ops-payload.generated.json',
)

/** A fixed clock, so the committed file only changes when a shape changes. */
const NOW = new Date('2026-09-09T12:00:00.000Z')
const STAGED_AT = jsonTimestampFromDate(new Date('2026-09-08T09:00:00.000Z'))
const ADMIN_SECRET = 'contract-fixture-secret-32-chars'

const FEEDS = { baseUrl: 'https://sjalvservice.malmo.se/forslag/', serviceId: '42' }

/** Malmö before anyone touched it: not Ansluten, never staged. */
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

/** Falun as an Ansluten Kommun looks in the list. */
const FALUN_ANSLUTEN = {
  municipality_code: 2080,
  safe_name: 'falun-2080',
  proper_name: 'Falun',
  in_system: true,
  base_url: 'https://sjalvservice.falun.se/forslag/',
  active_url: 'https://sjalvservice.falun.se/forslag/activedata/99',
  archived_url: 'https://sjalvservice.falun.se/forslag/archiveddata/99',
  staged_at: null,
  staged_synced_at: null,
  staged_prior_in_system: null,
  voting_threshold: 40,
  voting_threshold_manually_verified: true,
}

/** Malmö mid-staging, as the list shows it: staged, synced, not yet Ansluten. */
const MALMO_STAGED = {
  ...MALMO,
  base_url: FEEDS.baseUrl,
  active_url: 'https://sjalvservice.malmo.se/forslag/activedata/42',
  archived_url: 'https://sjalvservice.malmo.se/forslag/archiveddata/42',
  staged_at: STAGED_AT,
  staged_synced_at: STAGED_AT,
  staged_prior_in_system: false,
}

/** A history the estimator agrees with completely: Tröskel 40 at 100%. */
const CLEAR_HISTORY = [
  { standardized_decision: 'Utreds ej, för få röster', votes: 12 },
  { standardized_decision: 'Utreds ej, för få röster', votes: 39 },
  { standardized_decision: 'Utredning pågår', votes: 40 },
  { standardized_decision: 'Beslut fattat', votes: 55 },
]

/**
 * A history with one Förslag on the wrong side of every candidate — the shape
 * of a Kommun that moved its Tröskel during the period, which is what
 * `likely_changed` reports.
 */
const MOVED_HISTORY = [
  { standardized_decision: 'Utreds ej, för få röster', votes: 10 },
  { standardized_decision: 'Utreds ej, för få röster', votes: 20 },
  { standardized_decision: 'Utreds ej, för få röster', votes: 30 },
  { standardized_decision: 'Utreds ej, för få röster', votes: 35 },
  { standardized_decision: 'Utreds ej, för få röster', votes: 100 },
  { standardized_decision: 'Utredning pågår', votes: 40 },
  { standardized_decision: 'Beslut fattat', votes: 45 },
  { standardized_decision: 'Genomförs', votes: 50 },
  { standardized_decision: 'Genomförs ej', votes: 60 },
  { standardized_decision: 'Beslut fattat', votes: 70 },
]

/**
 * A history with evidence but nothing to estimate from: every Förslag is
 * below the first round value, so `votes - votes % 5` yields only zero and
 * there is no candidate Tröskel to score. This is the third no-estimate
 * reason, and the confirm form branches on it like the other two.
 */
const NO_CANDIDATE_HISTORY = [
  { standardized_decision: 'Utreds ej, för få röster', votes: 1 },
  { standardized_decision: 'Röstning pågår', votes: 3 },
  { standardized_decision: 'Utreds ej, för få röster', votes: 4 },
]

const okSync = { async run() {} }
const failingSync = {
  async run() {
    throw new Error('feed unreachable')
  },
}

function stagingStore(history) {
  const store = createMemoryConnectKommunStore([{ ...MALMO, staged_at: STAGED_AT }])
  store.seedHistory('malmo-1280', history)
  return store
}

async function stageBody(history, sync = okSync) {
  const result = await stageKommun(
    { adminSecret: ADMIN_SECRET, store: stagingStore(history), sync },
    { providedSecret: ADMIN_SECRET, safeName: 'malmo-1280', ...FEEDS, now: NOW },
  )
  assert.equal(result.status, 200)
  return result.body
}

async function confirmBody() {
  const store = stagingStore(CLEAR_HISTORY)
  await stageKommun(
    { adminSecret: ADMIN_SECRET, store, sync: okSync },
    { providedSecret: ADMIN_SECRET, safeName: 'malmo-1280', ...FEEDS, now: NOW },
  )
  const result = await confirmKommun(
    { adminSecret: ADMIN_SECRET, store },
    { providedSecret: ADMIN_SECRET, safeName: 'malmo-1280', troskel: 40, now: NOW },
  )
  assert.equal(result.status, 200)
  return result.body
}

/**
 * Every ops response body an operator's browser can receive, built the way
 * the routes build it.
 *
 * The list rows go through `withUnmappedDecisions` because that is what
 * `GET /api/admin/municipalities` answers with — the flag is part of the
 * contract, and a fixture that stopped at `toOpsMunicipality` would leave the
 * one field the kommun list renders unpinned.
 *
 * The refusals are here for the same reason the success bodies are. Each is a
 * different state the operator can act on — re-stage, stage again, fix the
 * number — so the page has a branch per `reason`, and a reason the backend
 * renames or adds has to redden that page rather than reach it as English
 * prose.
 */
async function buildContract() {
  return {
    list_ansluten: withUnmappedDecisions(toOpsMunicipality(FALUN_ANSLUTEN, NOW), true),
    list_staged: withUnmappedDecisions(toOpsMunicipality(MALMO_STAGED, NOW), false),
    stage_with_estimate: await stageBody(CLEAR_HISTORY),
    stage_with_moved_troskel: await stageBody(MOVED_HISTORY),
    stage_without_estimate: await stageBody([]),
    stage_without_candidate: await stageBody(NO_CANDIDATE_HISTORY),
    stage_sync_failed: await stageBody(CLEAR_HISTORY, failingSync),
    confirm_ansluten: await confirmBody(),
    confirm_refusals: Object.fromEntries(
      CONFIRM_REFUSAL_REASONS.map((reason) => [reason, confirmRefusal(reason)]),
    ),
  }
}

describe('the ops payload contract', () => {
  it('matches what the ops payload builders produce', async () => {
    const built = await buildContract()
    const serialised = `${JSON.stringify(built, null, 2)}\n`

    if (process.env.UPDATE_OPS_CONTRACT) {
      mkdirSync(dirname(CONTRACT_PATH), { recursive: true })
      writeFileSync(CONTRACT_PATH, serialised)
    }

    let committed
    try {
      committed = readFileSync(CONTRACT_PATH, 'utf8')
    } catch {
      assert.fail(
        `contracts/ops-payload.generated.json is missing. Regenerate it with ` +
          `UPDATE_OPS_CONTRACT=1 node --test api/lib/opsPayloadContract.test.js`,
      )
    }

    assert.deepEqual(
      JSON.parse(committed),
      built,
      'The ops payload has drifted from the committed contract. If the change is ' +
        'deliberate, regenerate with UPDATE_OPS_CONTRACT=1 node --test ' +
        'api/lib/opsPayloadContract.test.js — and expect the frontend contract ' +
        'test to fail next, which is the point.',
    )
    assert.equal(committed, serialised, 'Regenerate the contract file rather than editing it.')
  })

  it('covers every no-estimate reason the confirm form has to branch on', async () => {
    const contract = await buildContract()
    assert.equal(contract.stage_without_estimate.troskel_estimate, null)
    assert.equal(contract.stage_without_estimate.troskel_estimate_reason, 'no_history')
    assert.equal(contract.stage_without_candidate.troskel_estimate, null)
    assert.equal(contract.stage_without_candidate.troskel_estimate_reason, 'no_candidate')
    assert.equal(contract.stage_sync_failed.troskel_estimate_reason, 'sync_failed')
    assert.equal(typeof contract.stage_sync_failed.sync_error, 'string')
    assert.equal(contract.stage_with_moved_troskel.troskel_estimate.likely_changed, true)
    assert.equal(contract.stage_with_estimate.troskel_estimate.likely_changed, false)

    // The claim in this test's name, checked rather than asserted by example:
    // every reason `estimateTroskel` and `stageKommun` can emit is in the
    // fixture, so a fourth one cannot appear without landing here first.
    assert.deepEqual(
      new Set(
        [
          contract.stage_without_estimate,
          contract.stage_without_candidate,
          contract.stage_sync_failed,
        ].map((body) => body.troskel_estimate_reason),
      ),
      new Set(['no_history', 'no_candidate', 'sync_failed']),
    )
  })

  it('covers every refusal the confirm form has to branch on', async () => {
    const contract = await buildContract()

    assert.deepEqual(Object.keys(contract.confirm_refusals), [
      'not_staged',
      'expired_discarded',
      'expired_reverted',
      'no_mirror',
      'troskel_missing',
      'troskel_invalid',
    ])
    for (const [reason, refusal] of Object.entries(contract.confirm_refusals)) {
      assert.equal(refusal.body.reason, reason, 'each refusal names itself')
      assert.equal(typeof refusal.body.error, 'string')
    }
    // Reverted and discarded are one status and two opposite outcomes: the
    // first Kommun is Ansluten with its Förslag, the second is gone. The page
    // cannot say which unless the wire does.
    assert.equal(contract.confirm_refusals.expired_reverted.status, 409)
    assert.equal(contract.confirm_refusals.expired_discarded.status, 409)
    assert.notEqual(
      contract.confirm_refusals.expired_reverted.body.error,
      contract.confirm_refusals.expired_discarded.body.error,
    )
    assert.equal(contract.confirm_refusals.troskel_missing.status, 400)
    assert.equal(contract.confirm_refusals.troskel_invalid.status, 400)
  })
})
