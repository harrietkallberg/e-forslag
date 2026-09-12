/**
 * The ops decision-mapping store, defined once.
 *
 * `admin-decision-mappings.js` and `admin-municipalities.js` each carried
 * their own copy of this against Supabase, and every edit had to be made
 * twice. There is one now.
 *
 * Its surface is deliberately narrow: mappings can be listed and written,
 * Förslag can only be read for their raw labels. There is no way to write a
 * Förslag from here — that is ADR 0009 expressed as an interface.
 *
 * Raw labels come from `proposals`, not `proposals_public`. The view hides a
 * Förslag whose raw label nobody has mapped, which is exactly the Förslag
 * this store exists to surface; reading the view would report every Kommun as
 * fully mapped.
 */

import { execute, queryRows } from './db.js'
import { STATUS_ALLOWING_UTFALL } from './opsDecisionMappings.js'

export function createOpsDecisionStore() {
  return {
    /** @param {string} municipalitySafeName */
    async listMappings(municipalitySafeName) {
      return queryRows(
        `SELECT municipality_safe_name, raw_decision, standardized_decision, utfall
           FROM decision_mappings
          WHERE municipality_safe_name = $1
          ORDER BY raw_decision`,
        [municipalitySafeName],
      )
    },

    /**
     * The set of raw labels, which is all `unmappedRawDecisions` looks at —
     * it dedupes whatever it is given. Asking Postgres for the distinct set
     * instead of one row per Förslag is the same answer without dragging
     * Göteborg's 1,732 rows across the wire to throw them away.
     * @param {string} municipalitySafeName
     */
    async listProposalRawDecisions(municipalitySafeName) {
      const found = await queryRows(
        `SELECT DISTINCT raw_decision
           FROM proposals
          WHERE municipality_safe_name = $1`,
        [municipalitySafeName],
      )
      return found.map((row) => row.raw_decision)
    },

    /**
     * One row, upserted. `apply_ops_decision_mapping` used to write the
     * mapping and restamp every matching Förslag in one transaction; with
     * Status computed by join there is nothing left to reapply (ADR 0009),
     * so this is a plain upsert.
     *
     * Status and Utfall are decided in the same statement, so there is no
     * read-then-write for another save to slip between, and the row never
     * passes through a pair migration 0005's constraints refuse (ADR 0015):
     *
     *   - `utfall` in `row`: written as given (null clears it);
     *   - `utfall` left out: the row keeps the Utfall it has. The ops page
     *     that predates Utfall sends only a Status, and re-saving one of
     *     0005's rewritten rows must not erase what the Kommun decided. Phase
     *     B's workspace always sends `utfall`, so there this branch never fires;
     *   - any Status but Beslut fattat: cleared, whatever was sent.
     *
     * @param {{ municipality_safe_name: string, raw_decision: string, standardized_decision: string, utfall?: string | null }} row
     */
    async applyMapping(row) {
      await execute(
        `INSERT INTO decision_mappings
           (municipality_safe_name, raw_decision, standardized_decision, utfall)
         VALUES ($1, $2, $3, $4)
         ON CONFLICT (municipality_safe_name, raw_decision)
         DO UPDATE SET
           standardized_decision = EXCLUDED.standardized_decision,
           utfall = CASE
             WHEN EXCLUDED.standardized_decision <> $5 THEN NULL
             WHEN $6 THEN decision_mappings.utfall
             ELSE EXCLUDED.utfall
           END`,
        [
          row.municipality_safe_name,
          row.raw_decision,
          row.standardized_decision,
          row.utfall ?? null,
          STATUS_ALLOWING_UTFALL,
          !('utfall' in row),
        ],
      )
    },
  }
}
