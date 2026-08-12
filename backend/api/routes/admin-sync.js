import { Router } from 'express'
import { supabase } from '../index.js'
import { adminSync } from '../lib/adminSync.js'

export const adminSyncRouter = Router()

function getBearerToken(req) {
  const auth = req.get('authorization') || ''
  const m = auth.match(/^Bearer\s+(.+)$/i)
  return m ? m[1].trim() : null
}

function createSupabaseProposalsStore() {
  return {
    async upsert(municipalitySafeName, incoming) {
      if (incoming.length === 0) return 0
      const normalizedRows = incoming.map((r) => ({
        ...r,
        municipality_safe_name: municipalitySafeName,
      }))
      const { data, error } = await supabase
        .from('proposals')
        .upsert(normalizedRows, { onConflict: 'municipality_safe_name,matter_id' })
        .select('matter_id')
      if (error) throw error
      return (data ?? []).length
    },
    async listByMunicipality(municipalitySafeName) {
      const { data, error } = await supabase
        .from('proposals')
        .select(
          'matter_id, voting_active, rostlank, progress_num, standardized_decision, raw_decision',
        )
        .eq('municipality_safe_name', municipalitySafeName)
      if (error) throw error
      return data ?? []
    },
    async patchMatter(municipalitySafeName, matterId, fields) {
      const { error } = await supabase
        .from('proposals')
        .update(fields)
        .eq('municipality_safe_name', municipalitySafeName)
        .eq('matter_id', matterId)
      if (error) throw error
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
    const rows = body.rows
    const activeMatterIds = body.active_matter_ids
    const archivedMatterIds = body.archived_matter_ids
    const orphanStampAllowed = body.orphan_stamp_allowed
    const orphanFallback = body.orphan_fallback
    const baseUrl = body.base_url ?? null

    if (!municipalitySafeName || typeof municipalitySafeName !== 'string') {
      res.status(400).json({ error: 'municipality_safe_name is required' })
      return
    }
    if (!Array.isArray(rows)) {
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
    if (rows.length > 5000) {
      res.status(413).json({ error: 'Too many rows in one request (max 5000)' })
      return
    }

    const result = await adminSync(
      { proposals: createSupabaseProposalsStore() },
      {
        municipalitySafeName,
        rows,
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