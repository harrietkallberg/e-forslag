import { Router } from 'express'
import { supabase } from '../index.js'
import { toPublicMunicipality } from '../lib/toPublicMunicipality.js'

export const municipalitiesRouter = Router()

// Public map + CTA fields only (no active_url / archived_url scrape feeds).
municipalitiesRouter.get('/', async (_req, res) => {
  try {
    const { data, error } = await supabase
      .from('municipalities')
      .select(
        'municipality_code, in_system, proper_name, safe_name, coordinates, active_url, archived_url',
      )

    if (error) {
      res.status(500).json({ error: error.message })
      return
    }

    res.json((data ?? []).map(toPublicMunicipality))
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
