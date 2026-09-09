/**
 * Connecting a Kommun, in two requests (ADR 0006 as amended by ADR 0010).
 *
 * ADR 0006 established staged connect: persist the standard-provider feed URLs
 * immediately, sync, and only then let the Kommun become **Ansluten**, so no
 * visitor surface ever lists a Kommun with no Förslag. ADR 0010 keeps that and
 * splits the act in two, because a **Tröskel** has to be confirmed by a person
 * and HTTP cannot wait for one:
 *
 *   **stage**   persists the feeds, syncs with `in_system` still false, and
 *               returns the estimated Tröskel **without saving it**.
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
 * the operator sees what they are about to publish — but they reach no visitor
 * surface (`proposalsListFilter.js` requires Ansluten). The staging carries its
 * start time so an ops surface can show its **age**, and a staging nobody
 * confirms within `STAGING_MAX_AGE_MS` is discarded: its Förslag are deleted
 * and the clock is cleared. The feed URLs the operator typed survive that, as
 * they survive a failed sync (ADR 0006) — re-staging is then one request.
 *
 * `expireStagedKommuner` takes `now` and is idempotent, so a scheduled job can
 * own it whenever this repo grows one. Until then the ops list calls it, which
 * is the one surface where staging age is read.
 */

import { deriveStandardProviderFeeds } from './standardProviderFeeds.js'
import { estimateTroskel } from './estimateTroskel.js'
import { verifyAdminSecret } from './opsMunicipalities.js'
import { canonicalMunicipalitySafeName, GBG_MUNICIPALITY_SAFE_NAME } from './municipalitySafeName.js'
import { STAGING_MAX_AGE_MS, isStagingExpired, toStagingFields } from './staging.js'

export { GBG_MUNICIPALITY_SAFE_NAME, STAGING_MAX_AGE_MS }

export function isStandardProviderKommun(safeName) {
  return canonicalMunicipalitySafeName(safeName) !== GBG_MUNICIPALITY_SAFE_NAME
}

/**
 * The in-memory stand-in for `connectKommunStore.js`. `discardedStagings`
 * records what an expiry deleted, which is the one effect a caller cannot
 * observe by reading the Kommun back.
 */
export function createMemoryConnectKommunStore(seed = []) {
  /** @type {Map<string, object>} */
  const rows = new Map(seed.map((row) => [row.safe_name, { ...row }]))
  /** @type {Map<string, object[]>} */
  const historyByMunicipality = new Map()
  /** @type {string[]} */
  const discardedStagings = []

  const read = (safeName) => {
    const row = rows.get(safeName)
    return row ? { ...row } : null
  }

  return {
    discardedStagings,

    async findBySafeName(safeName) {
      return read(safeName)
    },
    async updateFeedUrls(safeName, feeds) {
      const row = rows.get(safeName)
      if (!row) return null
      Object.assign(row, feeds)
      return read(safeName)
    },
    async beginStaging(safeName, stagedAt) {
      const row = rows.get(safeName)
      if (!row) return null
      row.in_system = false
      row.staged_at = row.staged_at ?? stagedAt.toISOString()
      return read(safeName)
    },
    async confirm(safeName, threshold) {
      const row = rows.get(safeName)
      if (!row) return null
      row.in_system = true
      row.staged_at = null
      row.voting_threshold = threshold
      row.voting_threshold_manually_verified = true
      return read(safeName)
    },
    async listStagedBefore(cutoff) {
      return [...rows.values()]
        .filter((row) => row.staged_at && new Date(row.staged_at) < cutoff)
        .map((row) => row.safe_name)
        .sort()
    },
    async discardStaging(safeName) {
      const row = rows.get(safeName)
      if (!row) return null
      discardedStagings.push(safeName)
      historyByMunicipality.delete(safeName)
      row.staged_at = null
      row.in_system = false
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

/** What both requests answer with: the Kommun, plus how old its staging is. */
function toConnectResponse(row, now, extras = {}) {
  return {
    municipality_code: row.municipality_code,
    safe_name: row.safe_name,
    proper_name: row.proper_name,
    in_system: row.in_system,
    base_url: row.base_url ?? null,
    active_url: row.active_url ?? null,
    archived_url: row.archived_url ?? null,
    ...toStagingFields(row, now),
    voting_threshold: row.voting_threshold ?? null,
    voting_threshold_manually_verified: row.voting_threshold_manually_verified ?? false,
    ...extras,
  }
}

/** The estimate as JSON, in the API's snake_case. Never saved by staging. */
function toTroskelEstimate(estimate) {
  if (!estimate.ok) {
    return { troskel_estimate: null, troskel_estimate_reason: estimate.reason }
  }
  return {
    troskel_estimate: {
      threshold: estimate.threshold,
      confidence: estimate.confidence,
      agreed: estimate.agreed,
      considered: estimate.considered,
      likely_changed: estimate.likelyChanged,
    },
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
 * Leaves the Kommun **not** Ansluten whatever happens, including when the sync
 * succeeds — only `confirmKommun` flips that. Replacing the feeds of a Kommun
 * that is already Ansluten therefore takes it off Ansluten for the length of
 * the staging, which is ADR 0006's rule for a failed reconfiguration applied
 * to every reconfiguration: the operator has changed where the Förslag come
 * from, and nobody has looked at the result yet.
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

  await deps.store.updateFeedUrls(safeName, feeds)
  // Before the sync, not after: a Kommun being restaged must be off visitor
  // surfaces while its Förslag are replaced, and the staging clock has to
  // survive a sync that never returns.
  await deps.store.beginStaging(safeName, now)

  try {
    await deps.sync.run(safeName)
  } catch (err) {
    const failed = await deps.store.findBySafeName(safeName)
    return {
      status: 200,
      body: toConnectResponse(failed, now, {
        sync_error: err instanceof Error ? err.message : String(err),
        troskel_estimate: null,
      }),
    }
  }

  const history = await deps.store.listHistoryForTroskel(safeName)
  const row = await deps.store.findBySafeName(safeName)
  return {
    status: 200,
    body: toConnectResponse(row, now, toTroskelEstimate(estimateTroskel(history))),
  }
}

/** The operator's Tröskel: a positive whole number of votes, or nothing. */
function readConfirmedThreshold(value) {
  if (value == null || value === '') return null
  const threshold = Number(value)
  if (!Number.isInteger(threshold) || threshold <= 0) return null
  return threshold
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
 *           votingThreshold: unknown, now?: Date }} input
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
    return {
      status: 409,
      body: { error: 'Kommun is not staged; stage it before confirming' },
    }
  }
  if (isStagingExpired(row, now)) {
    await deps.store.discardStaging(safeName)
    return {
      status: 409,
      body: {
        error: 'Staging expired and its Förslag were discarded; stage the Kommun again',
      },
    }
  }

  const threshold = readConfirmedThreshold(input.votingThreshold)
  if (threshold === null) {
    return {
      status: 400,
      body: { error: 'voting_threshold is required: confirming is the operator stating it' },
    }
  }

  const confirmed = await deps.store.confirm(safeName, threshold)
  return { status: 200, body: toConnectResponse(confirmed, now) }
}

/**
 * Discard every staging older than `STAGING_MAX_AGE_MS`, deleting the Förslag
 * it mirrored. Idempotent, and takes `now`, so it is safe to call on a read
 * and ready for a scheduled job to own.
 *
 * @param {{ store: ConnectKommunStore }} deps
 * @param {{ now?: Date }} [options]
 * @returns {Promise<string[]>} the safe_names whose stagings were discarded
 */
export async function expireStagedKommuner(deps, { now = new Date() } = {}) {
  const cutoff = new Date(now.getTime() - STAGING_MAX_AGE_MS)
  const expired = await deps.store.listStagedBefore(cutoff)
  for (const safeName of expired) {
    await deps.store.discardStaging(safeName)
  }
  return expired
}
