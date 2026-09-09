import { Router } from 'express'
import { rows } from '../lib/db.js'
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
      const written = await rows(statement.text, statement.values)
      return written.length
    },

    /**
     * The reconcile weighs Status, and Status is what `proposals_public`
     * computes (ADR 0009/0011) — `proposals.standardized_decision` is gone.
     * Reading the view also means the reconcile never sees a Förslag it
     * cannot affect: one already delisted, or one whose raw label nobody has
     * mapped and which is therefore invisible to visitors either way.
     */
    async listByMunicipality(municipalitySafeName) {
      return rows(
        `SELECT matter_id, voting_active, rostlank, standardized_decision, raw_decision
           FROM proposals_public
          WHERE municipality_safe_name = $1`,
        [municipalitySafeName],
      )
    },

    /**
     * A patch can span both tables: source-owned columns land on `proposals`,
     * delisting lands on `proposal_enrichment`, which may not have a row yet
     * (ADR 0008).
     */
    async patchMatter(municipalitySafeName, matterId, fields) {
      const { proposals, enrichment } = splitProposalPatch(fields)

      const proposalColumns = Object.keys(proposals)
      if (proposalColumns.length > 0) {
        const assignments = proposalColumns.map(
          (column, i) => `${column} = $${i + 3}`,
        )
        await rows(
          `UPDATE proposals SET ${assignments.join(', ')}
            WHERE municipality_safe_name = $1 AND matter_id = $2`,
          [
            municipalitySafeName,
            matterId,
            ...proposalColumns.map((column) => proposals[column]),
          ],
        )
      }

      const enrichmentColumns = Object.keys(enrichment)
      if (enrichmentColumns.length > 0) {
        const placeholders = enrichmentColumns.map((_, i) => `$${i + 3}`)
        const assignments = enrichmentColumns.map(
          (column) => `${column} = EXCLUDED.${column}`,
        )
        await rows(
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
    const orphanFallback = body.orphan_fallback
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
    if (
      orphanFallback == null ||
      typeof orphanFallback !== 'object' ||
      Array.isArray(orphanFallback)
    ) {
      res.status(400).json({ error: 'orphan_fallback must be an object' })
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
        orphanFallback,
        baseUrl,
      },
    )

    res.json(result)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
