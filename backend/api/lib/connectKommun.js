/**
 * Connecting a Kommun, in two requests (ADR 0006 as amended by ADR 0010).
 *
 * ADR 0006 established staged connect: persist the standard-provider feed URLs
 * immediately, sync, and only then let the Kommun become **Ansluten**, so no
 * visitor surface ever lists a Kommun with no Förslag. ADR 0010 keeps that and
 * splits the act in two, because a **Tröskel** has to be confirmed by a person
 * and HTTP cannot wait for one:
 *
 *   **stage**   persists the feeds, syncs without publishing anything new,
 *               and returns the estimated Tröskel **without saving it**.
 *   **confirm** saves the Tröskel the operator accepted or overrode, as
 *               manually verified, and flips Ansluten.
 *
 * The old single `connectKommun` did exactly the wrong thing in both halves:
 * it flipped Ansluten first and then saved an inferred Tröskel nobody had
 * approved. A Tröskel is never treated as confirmed just because we computed
 * it, and a Kommun is never Ansluten because a fetch happened to succeed.
 *
 * ## Staging is a working state, not a resting one
 *
 * A staged Kommun's Förslag are in the database — that is the point, it is how
 * the operator sees what they are about to publish. For a Kommun that is not
 * yet Ansluten they reach no visitor surface (`proposalsListFilter.js` requires
 * Ansluten). The staging carries its start time so an ops surface can show its
 * **age**, and a staging nobody confirms within `STAGING_MAX_AGE_MS` ends by
 * itself. The feed URLs the operator typed survive every ending, as they
 * survive a failed sync (ADR 0006) — re-staging is then one request.
 *
 * ## Staging never un-publishes a working Kommun
 *
 * The two things staging can be are not the same act, and treating them as one
 * is how this file previously grew a path that deleted a live Kommun's
 * Förslag:
 *
 *   - Staging a Kommun **nobody has connected** is preparation. Nothing is
 *     published yet; if it is abandoned, expiry *discards* it and the mirrored
 *     Förslag go with it, having reached no visitor.
 *   - Restaging a Kommun that is **already Ansluten** — an operator correcting
 *     a feed URL — is an edit to something live. It stays Ansluten while its
 *     sync succeeds, because nothing about it has got worse; only a *failed*
 *     sync takes it off Ansluten, which is exactly ADR 0006's rule and no more
 *     than it. If that edit is abandoned, expiry *reverts* it — Ansluten
 *     restored, Förslag untouched.
 *
 * `staged_prior_in_system` is what carries that difference from the request
 * that can still see it to the expiry a fortnight later that cannot.
 *
 * `expireStagedKommuner` takes `now` and is idempotent, so a scheduled job can
 * own it whenever this repo grows one. Until then the ops list calls it, which
 * is the one surface where staging age is read.
 */

import { deriveStandardProviderFeeds } from './standardProviderFeeds.js'
import { estimateTroskel } from './estimateTroskel.js'
import { toOpsMunicipality, verifyAdminSecret } from './opsMunicipalities.js'
import { canonicalMunicipalitySafeName, GBG_MUNICIPALITY_SAFE_NAME } from './municipalitySafeName.js'
import {
  STAGING_MAX_AGE_MS,
  hasStagedMirror,
  isStagingExpired,
  stagingCutoff,
  wasAnslutenBeforeStaging,
} from './staging.js'

export { GBG_MUNICIPALITY_SAFE_NAME, STAGING_MAX_AGE_MS }

export function isStandardProviderKommun(safeName) {
  return canonicalMunicipalitySafeName(safeName) !== GBG_MUNICIPALITY_SAFE_NAME
}

/**
 * The in-memory stand-in for `connectKommunStore.js`. `discardedStagings` and
 * `revertedStagings` record how each expiry ended, which is the one effect a
 * caller cannot observe by reading the Kommun back — and the difference
 * between them is whether Förslag were deleted, so a test has to be able to
 * see it. `listHistoryForTroskel` doubles as the mirrored Förslag here: a
 * discard drops them, a revert must not.
 */
export function createMemoryConnectKommunStore(seed = []) {
  /** @type {Map<string, object>} */
  const rows = new Map(seed.map((row) => [row.safe_name, { ...row }]))
  /** @type {Map<string, object[]>} */
  const historyByMunicipality = new Map()
  /** @type {string[]} */
  const discardedStagings = []
  /** @type {string[]} */
  const revertedStagings = []

  const read = (safeName) => {
    const row = rows.get(safeName)
    return row ? { ...row } : null
  }
  const clearStaging = (row) => {
    row.staged_at = null
    row.staged_synced_at = null
    row.staged_prior_in_system = null
  }

  return {
    discardedStagings,
    revertedStagings,

    async findBySafeName(safeName) {
      return read(safeName)
    },
    async beginStaging(safeName, feeds, stagedAt) {
      const row = rows.get(safeName)
      if (!row) return null
      Object.assign(row, feeds)
      row.staged_at = row.staged_at ?? stagedAt.toISOString()
      row.staged_synced_at = null
      row.staged_prior_in_system = row.staged_prior_in_system ?? row.in_system
      return read(safeName)
    },
    async markStagingSynced(safeName, syncedAt) {
      const row = rows.get(safeName)
      if (!row) return null
      row.staged_synced_at = syncedAt.toISOString()
      row.in_system = row.in_system || row.staged_prior_in_system === true
      return read(safeName)
    },
    async markStagingSyncFailed(safeName) {
      const row = rows.get(safeName)
      if (!row) return null
      row.in_system = false
      return read(safeName)
    },
    async confirm(safeName, troskel) {
      const row = rows.get(safeName)
      if (!row) return null
      row.in_system = true
      clearStaging(row)
      row.voting_threshold = troskel
      row.voting_threshold_manually_verified = true
      return read(safeName)
    },
    async listStagedBefore(cutoff) {
      return [...rows.values()]
        .filter((row) => row.staged_at && new Date(row.staged_at) < cutoff)
        .sort((a, b) => a.safe_name.localeCompare(b.safe_name))
        .map((row) => ({
          safe_name: row.safe_name,
          staged_prior_in_system: row.staged_prior_in_system ?? null,
        }))
    },
    async discardStaging(safeName) {
      const row = rows.get(safeName)
      if (!row) return null
      discardedStagings.push(safeName)
      historyByMunicipality.delete(safeName)
      clearStaging(row)
      row.in_system = false
      return read(safeName)
    },
    async revertStaging(safeName) {
      const row = rows.get(safeName)
      if (!row) return null
      revertedStagings.push(safeName)
      clearStaging(row)
      row.in_system = true
      return read(safeName)
    },
    async listHistoryForTroskel(safeName) {
      return (historyByMunicipality.get(safeName) ?? []).map((row) => ({ ...row }))
    },
    seedHistory(safeName, proposals) {
      historyByMunicipality.set(safeName, proposals.map((row) => ({ ...row })))
    },
  }
}

/**
 * What both requests answer with: exactly the row the ops list shows, plus
 * whatever this request learned. Deliberately the same projection — an
 * operator staging a Kommun and an operator reading the list are looking at
 * the same thing, and two hand-written copies drifted apart the moment
 * staging added a field.
 */
function toConnectResponse(row, now, extras = {}) {
  return { ...toOpsMunicipality(row, now), ...extras }
}

/**
 * The estimate as JSON, in the API's snake_case. Never saved by staging.
 *
 * Both fields are always present, and `troskel_estimate_reason` is null
 * exactly when there is an estimate. A caller reading one field should not
 * have to distinguish `undefined` from `null` to find out whether the other
 * one is there — three exits used to answer in three shapes.
 *
 * The estimate's own number is `troskel`, not `threshold`: `voting_threshold`
 * is the storage label, which CONTEXT.md is explicit is not the word for this
 * at product level. The column keeps its name; the payload does not borrow it.
 */
function toTroskelEstimate(estimate) {
  if (!estimate.ok) {
    return { troskel_estimate: null, troskel_estimate_reason: estimate.reason }
  }
  return {
    troskel_estimate: {
      troskel: estimate.threshold,
      confidence: estimate.confidence,
      agreed: estimate.agreed,
      considered: estimate.considered,
      likely_changed: estimate.likelyChanged,
    },
    troskel_estimate_reason: null,
  }
}

/**
 * @typedef {ReturnType<typeof createMemoryConnectKommunStore>} ConnectKommunStore
 * @typedef {{ adminSecret: string | null | undefined, store: ConnectKommunStore,
 *             sync: { run(safeName: string): Promise<void> } }} ConnectDeps
 */

/**
 * Stage a Kommun: save its feeds, mirror its Förslag, estimate its Tröskel.
 *
 * Staging never makes a Kommun Ansluten — only `confirmKommun` does that — and
 * it never *un*-makes one either, except in the single case ADR 0006 names: a
 * sync that failed. A Kommun that was already Ansluten and whose sync succeeds
 * is a Kommun still serving the Förslag it was serving a second ago, from
 * feeds we have just proved we can read; taking it off every visitor surface
 * for the duration would be a self-inflicted outage.
 *
 * An earlier version staged unconditionally, un-publishing on the way in, on
 * the reasoning that "the operator has changed where the Förslag come from and
 * nobody has looked at the result yet". That reasoning does not survive
 * contact with expiry: nobody *can* look at the result — the ops UI has no
 * confirm control — so an edit to a live Kommun sat un-published until the
 * fortnight ran out and expiry deleted its Förslag. The un-publish belongs on
 * the failure path, where ADR 0006 put it, and nowhere else.
 *
 * @param {ConnectDeps} deps
 * @param {{ providedSecret: string | null | undefined, safeName: string,
 *           baseUrl: string, serviceId: string, activeFeedPath?: string,
 *           archivedFeedPath?: string, now?: Date }} input
 */
export async function stageKommun(deps, input) {
  const auth = verifyAdminSecret(deps, input.providedSecret)
  if (!auth.ok) return { status: auth.status, body: auth.body }

  const now = input.now ?? new Date()
  const safeName = String(input.safeName || '').trim()
  const baseUrl = String(input.baseUrl || '').trim()
  const serviceId = String(input.serviceId || '').trim()

  if (!safeName || !baseUrl || !serviceId) {
    return { status: 400, body: { error: 'safe_name, base_url, and service_id are required' } }
  }
  if (!isStandardProviderKommun(safeName)) {
    return { status: 400, body: { error: 'Odd providers are not supported by this form' } }
  }

  const existing = await deps.store.findBySafeName(safeName)
  if (!existing) {
    return { status: 404, body: { error: 'Kommun not found' } }
  }

  let feeds
  try {
    feeds = deriveStandardProviderFeeds(baseUrl, serviceId, {
      activePath: input.activeFeedPath,
      archivedPath: input.archivedFeedPath,
    })
  } catch (err) {
    return { status: 400, body: { error: err instanceof Error ? err.message : String(err) } }
  }

  // Feeds and clock in one write, before the sync: the staging has to survive
  // a sync that never returns, and a Kommun must never end up pointed at feed
  // URLs nobody has checked with no staging behind them to expire or confirm.
  // It also records whether this Kommun was Ansluten before any of this, which
  // is the only moment that fact is still knowable.
  await deps.store.beginStaging(safeName, feeds, now)

  try {
    await deps.sync.run(safeName)
  } catch (err) {
    // ADR 0006, and only here: a Kommun whose feeds we can no longer read
    // comes off Ansluten until a later sync succeeds.
    const failed = await deps.store.markStagingSyncFailed(safeName)
    return {
      status: 200,
      body: toConnectResponse(failed, now, {
        sync_error: err instanceof Error ? err.message : String(err),
        troskel_estimate: null,
        troskel_estimate_reason: 'sync_failed',
      }),
    }
  }

  await deps.store.markStagingSynced(safeName, now)

  const history = await deps.store.listHistoryForTroskel(safeName)
  const row = await deps.store.findBySafeName(safeName)
  return {
    status: 200,
    body: toConnectResponse(row, now, toTroskelEstimate(estimateTroskel(history))),
  }
}

/**
 * The operator's Tröskel: a positive whole number of votes.
 *
 * Two ways to have no Tröskel that used to answer the same way. "You did not
 * send one" and "what you sent is not a number of votes" are different
 * mistakes with different fixes — a form that forgot the field versus an
 * operator who typed something wrong — and an operator staring at a rejected
 * confirm deserves to be told which one they made.
 *
 * @returns {{ ok: true, troskel: number } | { ok: false, reason: 'missing' | 'invalid' }}
 */
function readConfirmedTroskel(value) {
  if (value == null || value === '') return { ok: false, reason: 'missing' }
  const troskel = Number(value)
  if (!Number.isInteger(troskel) || troskel <= 0) return { ok: false, reason: 'invalid' }
  return { ok: true, troskel }
}

/**
 * Why a confirm was refused, in a form a client can branch on.
 *
 * The prose below is a log line and a curl reader's explanation; it is not a
 * message any operator sees, because the ops surface speaks Swedish and each
 * of these is a different thing to *do*. Re-stating them in the client means
 * matching on English sentences, which is a contract nobody wrote down and
 * every rewording breaks — so the refusal carries its own name alongside the
 * sentence, and `contracts/ops-payload.generated.json` pins the set (ADR 0012).
 *
 * `expired_reverted` and `expired_discarded` are one status and two opposite
 * outcomes: the first Kommun is Ansluten with its Förslag, the second is gone.
 * Collapsing them loses the only fact the operator needs.
 *
 * @typedef {'not_staged' | 'expired_reverted' | 'expired_discarded' | 'no_mirror'
 *           | 'troskel_missing' | 'troskel_invalid'} ConfirmRefusalReason
 */
const CONFIRM_REFUSAL = {
  not_staged: {
    status: 409,
    error: 'Kommun is not staged; stage it before confirming',
  },
  expired_discarded: {
    status: 409,
    error: 'Staging expired and its Förslag were discarded; stage the Kommun again',
  },
  expired_reverted: {
    status: 409,
    error:
      'Staging expired; the Kommun is Ansluten again on its previous state, and its ' +
      'Förslag were kept. Stage it again to retry the change.',
  },
  no_mirror: {
    status: 409,
    error: 'Staging has no successful sync yet; stage the Kommun again',
  },
  troskel_missing: {
    status: 400,
    error: 'A Tröskel is required: confirming is the operator stating it',
  },
  troskel_invalid: {
    status: 400,
    error: 'A Tröskel must be a whole number of votes above zero',
  },
}

/**
 * Every way a confirm can be refused. The ops page must have a branch for
 * each, so the set is part of the contract rather than a fact you learn by
 * reading `confirmKommun` — `opsPayloadContract.test.js` writes it into the
 * fixture, and the frontend's own list is checked against it.
 *
 * @type {ConfirmRefusalReason[]}
 */
export const CONFIRM_REFUSAL_REASONS = /** @type {ConfirmRefusalReason[]} */ (
  Object.keys(CONFIRM_REFUSAL)
)

/**
 * A refusal as it goes on the wire.
 * @param {ConfirmRefusalReason} reason
 */
export function confirmRefusal(reason) {
  const { status, error } = CONFIRM_REFUSAL[reason]
  return { status, body: { error, reason } }
}

/** Which ending of an expired staging is which refusal. */
const EXPIRY_REFUSAL = {
  discarded: 'expired_discarded',
  reverted: 'expired_reverted',
}

/**
 * End a staging that has outlived its window, in the one way that is safe for
 * this Kommun.
 *
 * Both callers — the ops list's sweep and a confirm that arrives too late —
 * go through here, because the choice between deleting a Kommun's Förslag and
 * putting the Kommun back is not one to make twice.
 *
 * @param {ConnectKommunStore} store
 * @param {{ safe_name: string, staged_prior_in_system?: boolean | null }} row
 * @returns {Promise<'discarded' | 'reverted'>}
 */
async function endExpiredStaging(store, row) {
  if (wasAnslutenBeforeStaging(row)) {
    await store.revertStaging(row.safe_name)
    return 'reverted'
  }
  await store.discardStaging(row.safe_name)
  return 'discarded'
}

/**
 * Confirm a staged Kommun: save the Tröskel the operator stands behind and
 * make the Kommun Ansluten.
 *
 * The Tröskel is required. Confirming *is* the operator saying what the number
 * is — accepting the estimate or overriding it — so there is no confirm that
 * leaves it unset, and what is saved is always marked manually verified.
 *
 * @param {ConnectDeps} deps
 * @param {{ providedSecret: string | null | undefined, safeName: string,
 *           troskel: unknown, now?: Date }} input
 */
export async function confirmKommun(deps, input) {
  const auth = verifyAdminSecret(deps, input.providedSecret)
  if (!auth.ok) return { status: auth.status, body: auth.body }

  const now = input.now ?? new Date()
  const safeName = String(input.safeName || '').trim()
  const row = await deps.store.findBySafeName(safeName)
  if (!row) {
    return { status: 404, body: { error: 'Kommun not found' } }
  }
  if (!row.staged_at) {
    return confirmRefusal('not_staged')
  }
  if (isStagingExpired(row, now)) {
    const ending = await endExpiredStaging(deps.store, row)
    return confirmRefusal(EXPIRY_REFUSAL[ending])
  }
  if (!hasStagedMirror(row)) {
    // ADR 0006: a partial or failed sync must not flip Ansluten. Across two
    // requests that has to be a fact on the row, because confirm cannot see
    // what stage's sync did — otherwise confirming after a failed stage would
    // publish a Kommun with broken or absent Förslag, which is the exact
    // outcome staged connect exists to prevent.
    return confirmRefusal('no_mirror')
  }

  const stated = readConfirmedTroskel(input.troskel)
  if (!stated.ok) {
    return confirmRefusal(
      stated.reason === 'missing' ? 'troskel_missing' : 'troskel_invalid',
    )
  }

  const confirmed = await deps.store.confirm(safeName, stated.troskel)
  return { status: 200, body: toConnectResponse(confirmed, now) }
}

/**
 * End every staging older than `STAGING_MAX_AGE_MS`. Idempotent, and takes
 * `now`, so it is safe to call on a read and ready for a scheduled job to own.
 *
 * The two endings are reported separately because they are not the same
 * event. A `discarded` Kommun lost the Förslag this staging mirrored; a
 * `reverted` one lost nothing and is Ansluten again on the state it had before
 * an operator started editing it. A log line that called both "discarded"
 * would be describing a deletion that did not happen.
 *
 * @param {{ store: ConnectKommunStore }} deps
 * @param {{ now?: Date }} [options]
 * @returns {Promise<{ discarded: string[], reverted: string[] }>}
 */
export async function expireStagedKommuner(deps, { now = new Date() } = {}) {
  const expired = await deps.store.listStagedBefore(stagingCutoff(now))
  const ended = { discarded: [], reverted: [] }
  for (const row of expired) {
    ended[await endExpiredStaging(deps.store, row)].push(row.safe_name)
  }
  return ended
}
