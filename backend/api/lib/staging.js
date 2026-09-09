/**
 * How old a **staged kommun**'s staging is (ADR 0010).
 *
 * A staged Kommun's feed URLs are saved and its Förslag mirrored, but no
 * operator has confirmed it as Ansluten. CONTEXT.md is firm that staging is a
 * working state, not a resting one: it is shown to operators *with its age*,
 * and it expires if never confirmed. Both the connect requests and the ops
 * list have to say the same thing about that clock, so the arithmetic lives
 * here rather than in either of them.
 *
 * `municipalities.staged_at` is the whole state: a timestamp while a staging
 * is open, NULL when there is none. It is not the same fact as
 * `in_system = false` — most of the 290 kommuner are simply not Ansluten and
 * were never staged.
 */

/**
 * How long an unconfirmed staging lives. Long enough for an operator to chase
 * a Kommun about a broken feed over a couple of working weeks, short enough
 * that an abandoned attempt does not become furniture.
 */
export const STAGING_MAX_AGE_MS = 14 * 24 * 60 * 60 * 1000

const HOUR_MS = 60 * 60 * 1000

/**
 * When the open staging began, in epoch ms — null when none is open.
 * `staged_at` arrives as a string, in the Postgres form `pgTimestamp.js` pins
 * (`2026-09-09T12:00:00+00:00`), so every reader below parses it exactly once
 * through here rather than each repeating the guard and the parse.
 */
function stagingStartedMs(row) {
  const startedAt = row?.staged_at
  return startedAt ? new Date(startedAt).getTime() : null
}

/** Hours the staging has been open, rounded down; null when none is open. */
export function stagingAgeHours(row, now) {
  const startedMs = stagingStartedMs(row)
  if (startedMs === null) return null
  return Math.max(0, Math.floor((now.getTime() - startedMs) / HOUR_MS))
}

/** When the open staging is discarded unless confirmed; null when none is. */
export function stagingExpiresAt(row) {
  const startedMs = stagingStartedMs(row)
  if (startedMs === null) return null
  return new Date(startedMs + STAGING_MAX_AGE_MS).toISOString()
}

/** True only for an open staging that has outlived its window. */
export function isStagingExpired(row, now) {
  const startedMs = stagingStartedMs(row)
  if (startedMs === null) return false
  return now.getTime() - startedMs > STAGING_MAX_AGE_MS
}

/**
 * Whether the staging has a mirror behind it — a one-Kommun sync that
 * finished. ADR 0006 forbids a failed sync flipping Ansluten, and once connect
 * is two requests that guarantee lives in this flag, because confirm cannot
 * see whether stage's sync worked.
 */
export function hasStagedMirror(row) {
  return Boolean(row?.staged_synced_at)
}

/** The staging fields every ops-facing payload carries. */
export function toStagingFields(row, now) {
  return {
    staged_at: row?.staged_at ?? null,
    staged_synced_at: row?.staged_synced_at ?? null,
    staging_age_hours: stagingAgeHours(row, now),
    staging_expires_at: stagingExpiresAt(row),
  }
}
