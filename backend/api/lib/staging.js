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
 *
 * What a staging *costs* if it is abandoned is not the same for every Kommun,
 * which is why `staged_prior_in_system` exists alongside the clock. Staging a
 * Kommun nobody has ever connected risks nothing: expiry throws away Förslag
 * that reached no visitor. Restaging a Kommun that is already **Ansluten** —
 * an operator correcting a feed URL — is a live Kommun with real Förslag, and
 * expiry there must put it back where it was, not delete it. The row has to
 * remember which case it is, because expiry happens a fortnight after the
 * request that could still see the difference.
 */

import { jsonTimestampFromDate } from './pgTimestamp.js'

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

/**
 * When the open staging is discarded unless confirmed; null when none is.
 *
 * Rendered the way Postgres renders a timestamptz, not the way a JS `Date`
 * serialises itself: this value sits in the same payload as `staged_at`, which
 * came out of a column through `pgTimestamp.js`, and two spellings of the same
 * kind of instant in one object is a contract the client has to special-case.
 */
export function stagingExpiresAt(row) {
  const startedMs = stagingStartedMs(row)
  if (startedMs === null) return null
  return jsonTimestampFromDate(new Date(startedMs + STAGING_MAX_AGE_MS))
}

/**
 * The instant a staging must have started after, to still be alive at `now`.
 *
 * This is the one definition of the expiry window. `connectKommunStore`'s
 * `listStagedBefore` asks Postgres `staged_at < $1` with exactly this value,
 * and `isStagingExpired` below is the same comparison in JS — one rule, read
 * from one place, rather than two arrangements of `STAGING_MAX_AGE_MS` that
 * happen to agree today.
 */
export function stagingCutoff(now) {
  return new Date(now.getTime() - STAGING_MAX_AGE_MS)
}

/** True only for an open staging that has outlived its window. */
export function isStagingExpired(row, now) {
  const startedMs = stagingStartedMs(row)
  if (startedMs === null) return false
  return startedMs < stagingCutoff(now).getTime()
}

/**
 * Whether the Kommun was **Ansluten** when this staging opened.
 *
 * This is what decides whether expiry may delete: a staging that opened on a
 * live Kommun reverts to Ansluten with its Förslag intact, and only a staging
 * of a Kommun that was never Ansluten is discarded. `staged_prior_in_system`
 * is NULL whenever no staging is open, so this reads false then, which is
 * right — there is nothing to revert to.
 */
export function wasAnslutenBeforeStaging(row) {
  return row?.staged_prior_in_system === true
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
    // What expiry will do, said out loud: `true` means this Kommun is
    // Ansluten today and would be put back rather than emptied.
    staged_prior_in_system: row?.staged_prior_in_system ?? null,
  }
}
