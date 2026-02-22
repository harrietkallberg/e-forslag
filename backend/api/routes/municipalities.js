import { Router } from 'express'
import { supabase } from '../index.js'

export const municipalitiesRouter = Router()

// Read from municipalities table; only expose columns needed for the map (no active_url, archived_url, etc.)
municipalitiesRouter.get('/', async (_req, res) => {
  try {
    const { data, error } = await supabase
      .from('municipalities')
      .select('municipality_code, in_system, proper_name, safe_name, coordinates')

    if (error) {
      res.status(500).json({ error: error.message })
      return
    }

    const formatted = (data ?? []).map((m) => ({
      municipality_code: m.municipality_code,
      in_system: m.in_system,
      proper_name: m.proper_name,
      safe_name: m.safe_name,
      path: m.coordinates,
    }))

    res.json(formatted)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
