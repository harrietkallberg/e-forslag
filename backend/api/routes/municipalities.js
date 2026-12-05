import { Router } from 'express'
import { queryRows } from '../lib/db.js'
import { toPublicMunicipality } from '../lib/toPublicMunicipality.js'

export const municipalitiesRouter = Router()

// Names for the search page's Kommun filter: no map paths, no URLs.
municipalitiesRouter.get('/anslutna', async (_req, res) => {
  try {
    res.json(await queryRows('SELECT safe_name, proper_name FROM municipalities WHERE in_system'))
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})

// Public map + CTA fields only (no active_url / archived_url scrape feeds
// beyond what deriveLamnalank needs; toPublicMunicipality strips them).
municipalitiesRouter.get('/', async (_req, res) => {
  try {
    const found = await queryRows(
      `SELECT municipality_code, in_system, proper_name, safe_name,
              coordinates, active_url, archived_url
         FROM municipalities`,
    )
    res.json(found.map(toPublicMunicipality))
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
