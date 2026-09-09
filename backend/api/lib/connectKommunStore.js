/** Neon adapter for the two halves of connect (#51, ADR 0006 / ADR 0010). */

import { buildAssignments, maybeOne, one, queryRows, withTransaction } from './db.js'

const MUNICIPALITY_COLUMNS = `municipality_code, safe_name, proper_name, in_system,
  active_url, archived_url, base_url, staged_at, staged_synced_at,
  center_x, center_y, coordinates,
  voting_threshold, voting_threshold_manually_verified, missing_decision_map,
  last_fetched, created_at`

/** Columns `updateFeedUrls` may set — what deriveStandardProviderFeeds returns. */
const FEED_COLUMNS = ['base_url', 'active_url', 'archived_url']

function findBySafeName(safeName) {
  return maybeOne(
    `SELECT ${MUNICIPALITY_COLUMNS} FROM municipalities WHERE safe_name = $1`,
    [safeName],
  )
}

export function createConnectKommunStore() {
  return {
    findBySafeName,

    async updateFeedUrls(safeName, feeds) {
      const columns = FEED_COLUMNS.filter((column) => column in feeds)
      if (columns.length === 0) {
        return findBySafeName(safeName)
      }
      const assignments = buildAssignments(columns, 2)
      return one(
        `UPDATE municipalities SET ${assignments.join(', ')}
          WHERE safe_name = $1
      RETURNING ${MUNICIPALITY_COLUMNS}`,
        [safeName, ...columns.map((column) => feeds[column])],
      )
    },

    /**
     * Open a staging, or leave an open one where it is. `COALESCE` is the
     * whole point: a retry after a failed sync must not restart the clock, or
     * an operator could keep an abandoned attempt alive for ever by retrying.
     *
     * `staged_synced_at` is cleared unconditionally, because the mirror this
     * request is about to replace has not been made yet. Confirm refuses while
     * it is NULL, so a stage whose sync fails cannot leave a Kommun one
     * request away from being published with broken feeds (ADR 0006).
     */
    async beginStaging(safeName, stagedAt) {
      return one(
        `UPDATE municipalities
            SET in_system = false,
                staged_at = COALESCE(staged_at, $2),
                staged_synced_at = NULL
          WHERE safe_name = $1
      RETURNING ${MUNICIPALITY_COLUMNS}`,
        [safeName, stagedAt],
      )
    },

    /** The staging's one-Kommun sync finished; the mirror is good. */
    async markStagingSynced(safeName, syncedAt) {
      return one(
        `UPDATE municipalities SET staged_synced_at = $2
          WHERE safe_name = $1
      RETURNING ${MUNICIPALITY_COLUMNS}`,
        [safeName, syncedAt],
      )
    },

    /**
     * The confirm, as one statement: the Tröskel the operator stated, marked
     * manually verified, the staging closed and the Kommun Ansluten. Atomic by
     * construction — there is no ordering in which a Kommun is Ansluten with a
     * Tröskel nobody approved.
     */
    async confirm(safeName, threshold) {
      return one(
        `UPDATE municipalities
            SET voting_threshold = $2,
                voting_threshold_manually_verified = true,
                staged_at = NULL,
                staged_synced_at = NULL,
                in_system = true
          WHERE safe_name = $1
      RETURNING ${MUNICIPALITY_COLUMNS}`,
        [safeName, threshold],
      )
    },

    async listStagedBefore(cutoff) {
      const rows = await queryRows(
        `SELECT safe_name FROM municipalities
          WHERE staged_at IS NOT NULL AND staged_at < $1
          ORDER BY safe_name`,
        [cutoff],
      )
      return rows.map((row) => row.safe_name)
    },

    /**
     * Throw the staging away: the mirrored Förslag go, the clock is cleared,
     * the feed URLs stay so re-staging is one request.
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
              SET staged_at = NULL, staged_synced_at = NULL, in_system = false
            WHERE safe_name = $1
        RETURNING ${MUNICIPALITY_COLUMNS}`,
          [safeName],
        )
        return result.rows[0] ?? null
      })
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
