/**
 * Secret-gated ops kommuner list. Feed URLs stay here — never on the public API.
 */

import { timingSafeEqual } from 'node:crypto'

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

/** Ops list shape: identity, Ansluten, feeds, and voting threshold — not map geometry. */
export function toOpsMunicipality(row) {
  return {
    municipality_code: row.municipality_code,
    safe_name: row.safe_name,
    proper_name: row.proper_name,
    in_system: row.in_system,
    base_url: row.base_url ?? null,
    active_url: row.active_url ?? null,
    archived_url: row.archived_url ?? null,
    voting_threshold: row.voting_threshold ?? null,
    voting_threshold_manually_verified: row.voting_threshold_manually_verified ?? false,
  }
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
 * @param {{
 *   adminSecret: string | null | undefined,
 *   municipalities: { listAll(): Promise<object[]> },
 *   limiter?: { isLimited(clientKey: string): boolean, recordFailure(clientKey: string): void },
 * }} deps
 * @param {{ providedSecret: string | null | undefined, clientKey?: string }} input
 */
export async function listOpsMunicipalities(deps, { providedSecret, clientKey }) {
  const denied = authorizeOps(deps, { providedSecret, clientKey })
  if (denied) return denied
  const rows = await deps.municipalities.listAll()
  return { status: 200, body: rows.map(toOpsMunicipality) }
}
