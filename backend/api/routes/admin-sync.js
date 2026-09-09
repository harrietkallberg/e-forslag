import { Router } from 'express'
import {
  buildAssignments,
  buildPlaceholders,
  queryRows,
  withTransaction,
} from '../lib/db.js'
import { adminSync } from '../lib/adminSync.js'
import { buildProposalsUpsert, splitProposalPatch } from '../lib/proposalWrite.js'

export const adminSyncRouter = Router()

function getBearerToken(req) {
  const auth = req.get('authorization') || ''
  const m = auth.match(/^Bearer\s+(.+)$/i)
  return m ? m[1].trim() : null
}

function createProposalsStore() {
  return {
    async upsert(municipalitySafeName, incoming) {
      const statement = buildProposalsUpsert(municipalitySafeName, incoming)
      if (!statement) return 0
      const written = await queryRows(statement.text, statement.values)
      return written.length
    },

    /**
     * Every Förslag of the Kommun, carrying the Status `proposals_public`
     * computes for it (ADR 0009/0011) — `proposals.standardized_decision` is
     * gone, and the Status join is not re-implemented here.
     *
     * The reconcile iterates `proposals`, not the view: it has to clear
     * `voting_active` and backfill Röstlänk on every Förslag that left the
     * feed, including ones the view hides. ADR 0011 depends on that
     * ("a stale `true` cannot outlive the next successful sync").
     *
     * `visitor_visible` is the difference between "this Förslag has no
     * Status" and "we cannot read this Förslag's Status" — the view returns
     * the first and withholds the second. adminSync.js guards on it.
     *
     * `delisted_at` comes from `proposal_enrichment` and not from the view,
     * which cannot expose it: a delisted Förslag is precisely what the view
     * withholds. Reconcile needs it to spot a Förslag a feed has *returned*,
     * so that the determination can be cleared — nothing else can clear it.
     */
    async listByMunicipality(municipalitySafeName) {
      return queryRows(
        `SELECT p.matter_id, p.voting_active, p.rostlank, p.raw_decision,
                e.delisted_at,
                v.standardized_decision,
                (v.id IS NOT NULL) AS visitor_visible
           FROM proposals p
           LEFT JOIN proposal_enrichment e
             ON e.municipality_safe_name = p.municipality_safe_name
            AND e.matter_id = p.matter_id
           LEFT JOIN proposals_public v ON v.id = p.id
          WHERE p.municipality_safe_name = $1`,
        [municipalitySafeName],
      )
    },

    /**
     * A patch can span both tables: source-owned columns land on `proposals`,
     * delisting lands on `proposal_enrichment`, which may not have a row yet
     * (ADR 0008).
     *
     * One transaction, because the two halves are not independent. A
     * delisting patch clears `voting_active` on one table and writes
     * `delisted_at` on the other, and since Phase 0 `delisted_at` is a
     * *determination* the view honours unconditionally. A failure between
     * the statements would leave a Förslag neither Aktivt nor delisted, and
     * the next reconcile would not repair it — the view would show it with
     * no Status, which reconcile reads as a legitimate state. Both halves
     * land or neither does.
     */
    async patchMatter(municipalitySafeName, matterId, fields) {
      const { proposals, enrichment } = splitProposalPatch(fields)
      const proposalColumns = Object.keys(proposals)
      const enrichmentColumns = Object.keys(enrichment)
      if (proposalColumns.length === 0 && enrichmentColumns.length === 0) return

      await withTransaction(async (run) => {
        if (proposalColumns.length > 0) {
          await run(
            `UPDATE proposals
                SET ${buildAssignments(proposalColumns, 3).join(', ')}
              WHERE municipality_safe_name = $1 AND matter_id = $2`,
            [
              municipalitySafeName,
              matterId,
              ...proposalColumns.map((column) => proposals[column]),
            ],
          )
        }

        if (enrichmentColumns.length > 0) {
          const placeholders = buildPlaceholders(enrichmentColumns.length, 3)
          const assignments = enrichmentColumns.map(
            (column) => `${column} = EXCLUDED.${column}`,
          )
          await run(
            `INSERT INTO proposal_enrichment
               (municipality_safe_name, matter_id, ${enrichmentColumns.join(', ')})
             VALUES ($1, $2, ${placeholders.join(', ')})
             ON CONFLICT (municipality_safe_name, matter_id)
             DO UPDATE SET ${assignments.join(', ')}`,
            [
              municipalitySafeName,
              matterId,
              ...enrichmentColumns.map((column) => enrichment[column]),
            ],
          )
        }
      })
    },
  }
}

adminSyncRouter.post('/', async (req, res) => {
  try {
    const expected = process.env.SYNC_TOKEN
    if (!expected) {
      res.status(500).json({ error: 'Server missing SYNC_TOKEN' })
      return
    }

    const token = getBearerToken(req)
    if (!token || token !== expected) {
      res.status(401).json({ error: 'Unauthorized' })
      return
    }

    const body = req.body || {}
    const municipalitySafeName = body.municipality_safe_name
    const rowsIn = body.rows
    const activeMatterIds = body.active_matter_ids
    const archivedMatterIds = body.archived_matter_ids
    const orphanStampAllowed = body.orphan_stamp_allowed
    // `orphan_fallback` is deliberately not read. It carried the Status to
    // stamp on an orphan, from when delisting was a string; ADR 0008 made it a
    // timestamp and nothing has read the field since. The ETL stopped sending
    // it in the same commit that removed it here, and it is ignored rather
    // than rejected so that an older sync still sending it is accepted.
    const baseUrl = body.base_url ?? null

    if (!municipalitySafeName || typeof municipalitySafeName !== 'string') {
      res.status(400).json({ error: 'municipality_safe_name is required' })
      return
    }
    if (!Array.isArray(rowsIn)) {
      res.status(400).json({ error: 'rows must be an array' })
      return
    }
    if (!Array.isArray(activeMatterIds)) {
      res.status(400).json({ error: 'active_matter_ids must be an array' })
      return
    }
    if (!Array.isArray(archivedMatterIds)) {
      res.status(400).json({ error: 'archived_matter_ids must be an array' })
      return
    }
    if (typeof orphanStampAllowed !== 'boolean') {
      res.status(400).json({ error: 'orphan_stamp_allowed must be a boolean' })
      return
    }
    if (baseUrl != null && typeof baseUrl !== 'string') {
      res.status(400).json({ error: 'base_url must be a string when provided' })
      return
    }
    if (rowsIn.length > 5000) {
      res.status(413).json({ error: 'Too many rows in one request (max 5000)' })
      return
    }

    const result = await adminSync(
      { proposals: createProposalsStore() },
      {
        municipalitySafeName,
        rows: rowsIn,
        activeMatterIds,
        archivedMatterIds,
        orphanStampAllowed,
        baseUrl,
      },
    )

    res.json(result)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
