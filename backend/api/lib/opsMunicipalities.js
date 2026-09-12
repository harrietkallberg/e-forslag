/**
 * Secret-gated ops kommuner list. Feed URLs stay here — never on the public API.
 */

import { timingSafeEqual } from 'node:crypto'
import { toStagingFields } from './staging.js'

export const MIN_ADMIN_SECRET_LENGTH = 32

export function createMemoryOpsMunicipalitiesStore(seed = []) {
  return {
    async listAll() {
      return seed.map((row) => ({ ...row }))
    },
  }
}

/**
 * Limiter identity for failed ADMIN_SECRET guesses.
 * Uses the TCP peer only — never req.ip / X-Forwarded-For — so callers cannot
 * rotate a forwarded address to reset the failure window. A matching secret
 * is never throttled, so a shared reverse-proxy address cannot lock operators out.
 */
export function opsLimiterClientKey(req) {
  return req.socket?.remoteAddress || 'unknown'
}

/**
 * In-memory failed-guess window. Rejects immediately (no sleep) once the
 * client exceeds maxFailures in windowMs.
 */
export function createFailedSecretLimiter({
  maxFailures = 5,
  windowMs = 15 * 60 * 1000,
  now = () => Date.now(),
} = {}) {
  /** @type {Map<string, number[]>} */
  const failuresByClient = new Map()

  function prune(clientKey, t) {
    const cutoff = t - windowMs
    const kept = (failuresByClient.get(clientKey) ?? []).filter((at) => at > cutoff)
    if (kept.length === 0) failuresByClient.delete(clientKey)
    else failuresByClient.set(clientKey, kept)
    return kept
  }

  return {
    isLimited(clientKey) {
      if (!clientKey) return false
      return prune(clientKey, now()).length >= maxFailures
    },
    recordFailure(clientKey) {
      if (!clientKey) return
      const t = now()
      const kept = prune(clientKey, t)
      kept.push(t)
      failuresByClient.set(clientKey, kept)
    },
  }
}

function secretsMatch(expected, provided) {
  if (!expected || !provided) return false
  const a = Buffer.from(expected)
  const b = Buffer.from(provided)
  if (a.length !== b.length) return false
  return timingSafeEqual(a, b)
}

function adminSecretConfigured(secret) {
  return typeof secret === 'string' && secret.length >= MIN_ADMIN_SECRET_LENGTH
}

/** Shared ADMIN_SECRET gate for ops writes. */
export function verifyAdminSecret(deps, providedSecret) {
  if (!adminSecretConfigured(deps.adminSecret)) {
    return { ok: false, status: 500, body: { error: 'Server missing ADMIN_SECRET' } }
  }
  if (secretsMatch(deps.adminSecret, providedSecret)) {
    return { ok: true }
  }
  return { ok: false, status: 401, body: { error: 'Unauthorized' } }
}

/**
 * Ops list shape: identity, Ansluten, feeds, Tröskel and staging — not map
 * geometry.
 *
 * The staging fields are the point of ADR 0010's "shown to operators with its
 * age": a Kommun sitting at `in_system: false` says nothing about whether an
 * operator started connecting it last night or gave up on it a fortnight ago.
 * `staged_at` and `staging_age_hours` are that difference.
 */
export function toOpsMunicipality(row, now = new Date()) {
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
  }
}

/**
 * The one extra field the kommun *list* carries and the connect responses do
 * not.
 *
 * How many raw decision labels of a Kommun nobody has mapped is a question
 * about its mirrored Förslag, answered per row by the route out of a second
 * store — so it is not part of `toOpsMunicipality`, which projects one
 * municipalities row and nothing else. It is part of the list's contract all
 * the same, and the contract fixture must be able to build a list row without
 * hand-writing its last field (ADR 0012).
 *
 * A count rather than a yes/no, because the Beslutsmappning picker shows how
 * many labels each Kommun still has to map: each one hides its Förslag from
 * visitors (ADR 0009), so the number is the size of the outage.
 *
 * @param {ReturnType<typeof toOpsMunicipality>} opsRow
 * @param {number} unmappedLabelCount
 */
export function withUnmappedLabelCount(opsRow, unmappedLabelCount) {
  return { ...opsRow, unmapped_label_count: unmappedLabelCount }
}

/**
 * @param {{
 *   adminSecret: string | null | undefined,
 *   limiter?: { isLimited(clientKey: string): boolean, recordFailure(clientKey: string): void },
 * }} deps
 * @param {{ providedSecret: string | null | undefined, clientKey?: string }} input
 * @returns {{ status: number, body: { error: string } } | null} denial, or null when the secret matches
 */
export function authorizeOps(deps, { providedSecret, clientKey }) {
  if (!adminSecretConfigured(deps.adminSecret)) {
    return { status: 500, body: { error: 'Server missing ADMIN_SECRET' } }
  }
  if (secretsMatch(deps.adminSecret, providedSecret)) {
    return null
  }
  if (deps.limiter?.isLimited(clientKey ?? '')) {
    return { status: 429, body: { error: 'Too many attempts' } }
  }
  deps.limiter?.recordFailure(clientKey ?? '')
  return { status: 401, body: { error: 'Unauthorized' } }
}

/**
 * The whole ops listing request: the gate, the housekeeping the listing has to
 * be true after, and the rows.
 *
 * `authorizeOps` runs here and nowhere else on the way in. It used to run
 * twice — once in the route, to gate the expiry sweep, and again inside this
 * function — so one failed guess could be counted twice or not at all,
 * depending on which of the two calls was handed the limiter. One request,
 * one gate.
 *
 * `expireStagings` runs before the read, so the list an operator sees is the
 * truth rather than a promise: a staging whose window ran out overnight has
 * already ended by the time its row is projected. It is a dependency rather
 * than a direct call because this module knows nothing about connect, and
 * because the day this repo grows a scheduler the route simply stops passing
 * it.
 *
 * @param {{
 *   adminSecret: string | null | undefined,
 *   municipalities: { listAll(): Promise<object[]> },
 *   limiter?: { isLimited(clientKey: string): boolean, recordFailure(clientKey: string): void },
 *   expireStagings?: (now: Date) => Promise<unknown>,
 * }} deps
 * @param {{ providedSecret: string | null | undefined, clientKey?: string, now?: Date }} input
 */
export async function listOpsMunicipalities(deps, { providedSecret, clientKey, now }) {
  const denied = authorizeOps(deps, { providedSecret, clientKey })
  if (denied) return denied
  const at = now ?? new Date()
  if (deps.expireStagings) await deps.expireStagings(at)
  const rows = await deps.municipalities.listAll()
  return { status: 200, body: rows.map((row) => toOpsMunicipality(row, at)) }
}
