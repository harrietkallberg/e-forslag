/** Neon adapter for staged connect (#51). */

import { maybeOne, one, queryRows } from './db.js'

const MUNICIPALITY_COLUMNS = `municipality_code, safe_name, proper_name, in_system,
  active_url, archived_url, base_url, center_x, center_y, coordinates,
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
      const assignments = columns.map((column, i) => `${column} = $${i + 2}`)
      return one(
        `UPDATE municipalities SET ${assignments.join(', ')}
          WHERE safe_name = $1
      RETURNING ${MUNICIPALITY_COLUMNS}`,
        [safeName, ...columns.map((column) => feeds[column])],
      )
    },

    async setInSystem(safeName, inSystem) {
      return one(
        `UPDATE municipalities SET in_system = $2
          WHERE safe_name = $1
      RETURNING ${MUNICIPALITY_COLUMNS}`,
        [safeName, inSystem],
      )
    },

    async setVotingThreshold(safeName, threshold, manuallyVerified) {
      return one(
        `UPDATE municipalities
            SET voting_threshold = $2, voting_threshold_manually_verified = $3
          WHERE safe_name = $1
      RETURNING ${MUNICIPALITY_COLUMNS}`,
        [safeName, threshold, manuallyVerified],
      )
    },

    /**
     * Threshold inference reads the visitor view, so a Status ADR 0005 keeps
     * off every visitor surface cannot reach the estimator either — the view
     * already omits *Avvisat utan publicering* and *Ej längre listad*
     * (ADR 0009), which is what the store used to filter out in JS. A visible
     * Förslag can still have no Status at all; those carry no signal and are
     * excluded here, as they were before.
     */
    async listArchivedProposalsForInference(safeName) {
      return queryRows(
        `SELECT standardized_decision, votes
           FROM proposals_public
          WHERE municipality_safe_name = $1
            AND NOT voting_active
            AND standardized_decision IS NOT NULL`,
        [safeName],
      )
    },
  }
}
