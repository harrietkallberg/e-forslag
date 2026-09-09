/** Neon adapter for the two halves of connect (#51, ADR 0006 / ADR 0010). */

import { buildAssignments, maybeOne, one, queryRows, withTransaction } from './db.js'

const MUNICIPALITY_COLUMNS = `municipality_code, safe_name, proper_name, in_system,
  active_url, archived_url, base_url,
  staged_at, staged_synced_at, staged_prior_in_system,
  center_x, center_y, coordinates,
  voting_threshold, voting_threshold_manually_verified, missing_decision_map,
  last_fetched, created_at`

/** Columns `beginStaging` may set — what deriveStandardProviderFeeds returns. */
const FEED_COLUMNS = ['base_url', 'active_url', 'archived_url']

/** Every column that describes an open staging, cleared together. */
const NO_STAGING = `staged_at = NULL, staged_synced_at = NULL,
                staged_prior_in_system = NULL`

function findBySafeName(safeName) {
  return maybeOne(
    `SELECT ${MUNICIPALITY_COLUMNS} FROM municipalities WHERE safe_name = $1`,
    [safeName],
  )
}

export function createConnectKommunStore() {
  return {
    findBySafeName,

    /**
     * Open a staging: save the feed URLs the operator typed and start the
     * clock, in **one statement**.
     *
     * The two used to be separate UPDATEs on the same row, which meant a
     * failure between them left a Kommun carrying new feed URLs with no
     * staging behind them — pointed at a feed nobody had checked, with nothing
     * to expire and nothing to confirm. One statement is stronger than a
     * transaction around two: there is no interleaving to reason about.
     *
     * `COALESCE(staged_at, $n)` is the reason the clock is not simply set: a
     * retry after a failed sync must not restart it, or an operator could keep
     * an abandoned attempt alive for ever by retrying.
     * `COALESCE(staged_prior_in_system, in_system)` records — once, on the
     * first attempt — whether this Kommun was Ansluten before any of this
     * started, which is what expiry needs a fortnight later to know whether it
     * may delete. It has to be COALESCEd for the same reason the clock is: by
     * the second attempt `in_system` may already have been pulled down by the
     * first attempt's failed sync, and reading it again would record `false`
     * for a Kommun that was live.
     *
     * `in_system` itself is deliberately **not** touched. Staging a live
     * Kommun does not un-publish it; only a *failed* sync does (ADR 0006).
     *
     * `staged_synced_at` is cleared unconditionally, because the mirror this
     * request is about to replace has not been made yet. Confirm refuses while
     * it is NULL, so a stage whose sync fails cannot leave a Kommun one
     * request away from being published with broken feeds (ADR 0006).
     */
    async beginStaging(safeName, feeds, stagedAt) {
      const columns = FEED_COLUMNS.filter((column) => column in feeds)
      const assignments = buildAssignments(columns, 3)
      return one(
        `UPDATE municipalities
            SET staged_at = COALESCE(staged_at, $2),
                staged_synced_at = NULL,
                staged_prior_in_system = COALESCE(staged_prior_in_system, in_system)
                ${assignments.length ? `, ${assignments.join(', ')}` : ''}
          WHERE safe_name = $1
      RETURNING ${MUNICIPALITY_COLUMNS}`,
        [safeName, stagedAt, ...columns.map((column) => feeds[column])],
      )
    },

    /**
     * The staging's one-Kommun sync finished; the mirror is good.
     *
     * A Kommun that was Ansluten when the staging opened is Ansluten again —
     * ADR 0006's "until a later sync succeeds", which is what makes it safe to
     * pull a live Kommun down on a failed sync in the first place. A Kommun
     * that was never Ansluten stays where it is: only *confirm* publishes it,
     * once a person has stated its Tröskel (ADR 0010).
     */
    async markStagingSynced(safeName, syncedAt) {
      return one(
        `UPDATE municipalities
            SET staged_synced_at = $2,
                in_system = in_system OR COALESCE(staged_prior_in_system, false)
          WHERE safe_name = $1
      RETURNING ${MUNICIPALITY_COLUMNS}`,
        [safeName, syncedAt],
      )
    },

    /**
     * The staging's sync failed. ADR 0006: the new URLs stay so the operator
     * can fix them and retry, and the Kommun comes off Ansluten until a later
     * sync succeeds — a Kommun whose feeds we can no longer read must not go
     * on being listed as though we could.
     */
    async markStagingSyncFailed(safeName) {
      return one(
        `UPDATE municipalities SET in_system = false
          WHERE safe_name = $1
      RETURNING ${MUNICIPALITY_COLUMNS}`,
        [safeName],
      )
    },

    /**
     * The confirm, as one statement: the Tröskel the operator stated, marked
     * manually verified, the staging closed and the Kommun Ansluten. Atomic by
     * construction — there is no ordering in which a Kommun is Ansluten with a
     * Tröskel nobody approved.
     */
    async confirm(safeName, troskel) {
      return one(
        `UPDATE municipalities
            SET voting_threshold = $2,
                voting_threshold_manually_verified = true,
                ${NO_STAGING},
                in_system = true
          WHERE safe_name = $1
      RETURNING ${MUNICIPALITY_COLUMNS}`,
        [safeName, troskel],
      )
    },

    /**
     * The open stagings that started before `cutoff`, with the one fact that
     * decides what ending them means. `staged_prior_in_system` travels with
     * the name because the caller chooses between reverting and discarding,
     * and a second read per Kommun to learn it would be a second read that
     * could disagree with this one.
     */
    async listStagedBefore(cutoff) {
      return queryRows(
        `SELECT safe_name, staged_prior_in_system FROM municipalities
          WHERE staged_at IS NOT NULL AND staged_at < $1
          ORDER BY safe_name`,
        [cutoff],
      )
    },

    /**
     * Throw the staging away: the mirrored Förslag go, the clock is cleared,
     * the feed URLs stay so re-staging is one request.
     *
     * **Only ever for a Kommun that was not Ansluten when the staging opened.**
     * The DELETE below is why: for a never-connected Kommun those Förslag
     * reached no visitor and losing them costs nothing but a re-sync, while
     * for a live Kommun the same statement would erase real content and empty
     * a Kommun visitors are reading. `connectKommun` picks between this and
     * `revertStaging`; nothing should call this without making that choice.
     *
     * `proposal_enrichment` is deliberately left behind. It is not foreign
     * keyed to `proposals` precisely so an ingest cannot destroy derived data
     * (ADR 0008); an orphan row is inert, and if the Kommun is staged again
     * its Ämne and summaries come back with it.
     */
    async discardStaging(safeName) {
      return withTransaction(async (run) => {
        await run(`DELETE FROM proposals WHERE municipality_safe_name = $1`, [safeName])
        const result = await run(
          `UPDATE municipalities
              SET ${NO_STAGING}, in_system = false
            WHERE safe_name = $1
        RETURNING ${MUNICIPALITY_COLUMNS}`,
          [safeName],
        )
        return result.rows[0] ?? null
      })
    },

    /**
     * End the staging of a Kommun that was already Ansluten, by putting it
     * back: the clock is cleared, Ansluten is restored, and **nothing is
     * deleted**.
     *
     * An operator who edits a live Kommun's feed URLs and then goes quiet has
     * abandoned an edit, not the Kommun. The feed URLs they typed stay, as
     * they stay through every other ending of a staging (ADR 0006) — this is
     * the same Kommun it was, syncing from wherever it was last told to.
     */
    async revertStaging(safeName) {
      return one(
        `UPDATE municipalities
            SET ${NO_STAGING}, in_system = true
          WHERE safe_name = $1
      RETURNING ${MUNICIPALITY_COLUMNS}`,
        [safeName],
      )
    },

    /**
     * The Kommun's history, as the Tröskel estimator wants it.
     *
     * Reading `proposals_public` is not only convenient — it is the right
     * population. The two Status values ADR 0005 keeps off every visitor
     * surface are exactly the two that say nothing about votes: *Avvisat utan
     * publicering* is a Förslag rejected before publication, so it never
     * collected any, and *Ej längre listad* leaves no trustworthy municipal
     * outcome. `estimateTroskel` carries the full argument.
     *
     * Förslag with no Status carry no evidence either and are dropped here;
     * *Röstning pågår* is kept, which is a change from the old rule — an open
     * Förslag's vote count still says something about where the bar is not.
     */
    async listHistoryForTroskel(safeName) {
      return queryRows(
        `SELECT standardized_decision, votes
           FROM proposals_public
          WHERE municipality_safe_name = $1
            AND standardized_decision IS NOT NULL`,
        [safeName],
      )
    },
  }
}
