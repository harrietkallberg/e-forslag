import { Router } from 'express'
import { supabase } from '../index.js'

export const adminSyncRouter = Router()

function getBearerToken(req) {
  const auth = req.get('authorization') || ''
  const m = auth.match(/^Bearer\s+(.+)$/i)
  return m ? m[1].trim() : null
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

    const { municipality_safe_name: municipalitySafeName, rows } = req.body || {}
    if (!municipalitySafeName || typeof municipalitySafeName !== 'string') {
      res.status(400).json({ error: 'municipality_safe_name is required' })
      return
    }
    if (!Array.isArray(rows)) {
      res.status(400).json({ error: 'rows must be an array' })
      return
    }
    if (rows.length === 0) {
      res.status(200).json({ ok: true, upserted: 0 })
      return
    }
    if (rows.length > 5000) {
      res.status(413).json({ error: 'Too many rows in one request (max 5000)' })
      return
    }

    const normalizedRows = rows.map((r) => ({
      ...r,
      municipality_safe_name: municipalitySafeName,
    }))

    const { data, error } = await supabase
      .from('proposals')
      .upsert(normalizedRows, { onConflict: 'municipality_safe_name,matter_id' })
      .select('matter_id')

    if (error) {
      res.status(500).json({ error: error.message })
      return
    }

    res.json({ ok: true, upserted: (data ?? []).length })
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})

