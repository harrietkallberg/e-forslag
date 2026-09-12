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

import { execute, maybeOne, queryRows, withRollback } from './db.js'
import { STATUS_ALLOWING_UTFALL } from './opsDecisionMappings.js'

/**
 * Every Förslag of one Kommun as a visitor surface would show it: the Status
 * and Utfall `proposals_public` resolves, or `visible: false` when the view
 * leaves the Förslag out. Read from `proposals` so the Förslag the view hides
 * are there to be counted; the Status is only ever the view's.
 */
const RESOLVED_FORSLAG_SQL = `
  SELECT p.id::text AS id, v.standardized_decision, v.utfall, (v.id IS NOT NULL) AS visible
    FROM proposals p
    LEFT JOIN proposals_public v ON v.id = p.id
   WHERE p.municipality_safe_name = $1`

/**
 * The one statement that writes a set of drafts: Spara runs it and commits,
 * the preview runs it and rolls back, so what Granska shows is what Spara
 * would do. Each draft sets the row's Status, Utfall and note exactly as
 * given.
 *
 * @param {string} municipalitySafeName
 * @param {Array<{ raw_decision: string, standardized_decision: string, utfall: string | null, needs_new_value_note: string | null }>} drafts
 */
function draftsUpsert(municipalitySafeName, drafts) {
  const rows = drafts.map((draft) => ({
    raw_decision: draft.raw_decision,
    standardized_decision: draft.standardized_decision,
    utfall: draft.utfall,
    needs_new_value_note: draft.needs_new_value_note,
  }))
  return {
    text: `INSERT INTO decision_mappings
             (municipality_safe_name, raw_decision, standardized_decision, utfall,
              needs_new_value_note)
           SELECT $1, d.raw_decision, d.standardized_decision, d.utfall, d.needs_new_value_note
             FROM jsonb_to_recordset($2::jsonb)
                  AS d(raw_decision TEXT, standardized_decision TEXT, utfall TEXT,
                       needs_new_value_note TEXT)
           ON CONFLICT (municipality_safe_name, raw_decision)
           DO UPDATE SET
             standardized_decision = EXCLUDED.standardized_decision,
             utfall = EXCLUDED.utfall,
             needs_new_value_note = EXCLUDED.needs_new_value_note`,
    values: [municipalitySafeName, JSON.stringify(rows)],
  }
}

export function createOpsDecisionStore() {
  return {
    /**
     * The Kommun's name and Tröskel (ADR 0010), or null when there is no such
     * Kommun.
     * @param {string} municipalitySafeName
     */
    async getKommun(municipalitySafeName) {
      return maybeOne(
        `SELECT safe_name, proper_name, voting_threshold, voting_threshold_manually_verified
           FROM municipalities
          WHERE safe_name = $1`,
        [municipalitySafeName],
      )
    },

    /** @param {string} municipalitySafeName */
    async listMappings(municipalitySafeName) {
      return queryRows(
        `SELECT municipality_safe_name, raw_decision, standardized_decision, utfall,
                needs_new_value_note
           FROM decision_mappings
          WHERE municipality_safe_name = $1
          ORDER BY raw_decision`,
        [municipalitySafeName],
      )
    },

    /**
     * One row per Förslag that carries a raw label, with what the workspace
     * counts (title, votes) and what a preview resolves Status from the way
     * `proposals_public` does: `voting_active`, and whether reconcile delisted
     * it, which beats any mapping (ADR 0002, 0009, 0011).
     *
     * Per Förslag rather than aggregated in SQL, so the counting, the median
     * and the resolution live once, in `opsDecisionMappings.js`, where they
     * are tested. The largest Kommun is Göteborg's ~1,700 short rows.
     * @param {string} municipalitySafeName
     */
    async listProposalLabels(municipalitySafeName) {
      return queryRows(
        `SELECT p.raw_decision, p.title, p.votes, p.voting_active,
                (e.delisted_at IS NOT NULL) AS delisted
           FROM proposals p
           LEFT JOIN proposal_enrichment e
             ON e.municipality_safe_name = p.municipality_safe_name
            AND e.matter_id = p.matter_id
          WHERE p.municipality_safe_name = $1
            AND p.raw_decision IS NOT NULL
          ORDER BY p.matter_id`,
        [municipalitySafeName],
      )
    },

    /**
     * Every draft of one Spara, written as **one statement**, so all of them
     * land or none does (spec, Phase B). Postgres runs a single statement as
     * its own transaction: when any row breaks a constraint — the national
     * Status and Utfall CHECKs, Utfall only with Beslut fattat (0005), a blank
     * note (0007) — the statement fails and no row of it is written. There is
     * no loop of upserts that could stop half-way, and no BEGIN/COMMIT to get
     * wrong on the pooler.
     *
     * Each draft states the row's whole meaning, so all three columns are
     * written as given: unlike `applyMapping`, nothing is kept from before.
     * The lib has already checked every draft; the constraints are the second
     * line, not the first.
     *
     * @param {string} municipalitySafeName
     * @param {Array<{ raw_decision: string, standardized_decision: string, utfall: string | null, needs_new_value_note: string | null }>} drafts
     */
    async applyDrafts(municipalitySafeName, drafts) {
      const upsert = draftsUpsert(municipalitySafeName, drafts)
      await execute(upsert.text, upsert.values)
    },

    /**
     * Granska, answered by the database: the Kommun's Förslag as
     * `proposals_public` shows them, the drafts applied with Spara's own
     * statement, and the view read again — all in one transaction that is
     * always rolled back (`withRollback`), so nothing is ever committed, not
     * even when a statement fails. There is no copy of the view's rule
     * anywhere else to drift from it (ADR 0009).
     *
     * @param {string} municipalitySafeName
     * @param {Parameters<typeof draftsUpsert>[1]} drafts
     */
    async previewDrafts(municipalitySafeName, drafts) {
      const upsert = draftsUpsert(municipalitySafeName, drafts)
      return withRollback(async (run) => {
        const before = await run(RESOLVED_FORSLAG_SQL, [municipalitySafeName])
        await run(upsert.text, upsert.values)
        const after = await run(RESOLVED_FORSLAG_SQL, [municipalitySafeName])
        return { before: before.rows, after: after.rows }
      })
    },

    /** Every mapping flagged "behöver nytt värde", with its Kommun's name. */
    async listFlaggedMappings() {
      return queryRows(
        `SELECT m.municipality_safe_name, mu.proper_name, m.raw_decision,
                m.standardized_decision, m.utfall, m.needs_new_value_note
           FROM decision_mappings m
           JOIN municipalities mu ON mu.safe_name = m.municipality_safe_name
          WHERE m.needs_new_value_note IS NOT NULL
          ORDER BY m.municipality_safe_name, m.raw_decision`,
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
