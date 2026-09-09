import { Router } from 'express'
import { maybeOne, one } from '../lib/db.js'
import { countEfterfragan, recordEfterfragan } from '../lib/efterfragan.js'
import { canonicalMunicipalitySafeName } from '../lib/municipalitySafeName.js'

export const efterfraganRouter = Router()

const CLIENT_TOKEN_HEADER = 'x-client-token'

function createMunicipalitiesLookup() {
  return {
    async findBySafeName(safeName) {
      return maybeOne(
        'SELECT safe_name, in_system FROM municipalities WHERE safe_name = $1',
        [safeName],
      )
    },
  }
}

function createEfterfraganStore() {
  return {
    async upsert(clientToken, municipalitySafeName) {
      // Tokens are the unit of the signal, so a repeat is a no-op rather
      // than a second row.
      await one(
        `INSERT INTO efterfragan (client_token, municipality_safe_name)
         VALUES ($1, $2)
         ON CONFLICT (client_token, municipality_safe_name)
         DO UPDATE SET client_token = EXCLUDED.client_token
         RETURNING id`,
        [clientToken, municipalitySafeName],
      )
    },
    async countDistinctTokens(municipalitySafeName) {
      const row = await one(
        `SELECT count(*)::int AS count
           FROM efterfragan
          WHERE municipality_safe_name = $1`,
        [municipalitySafeName],
      )
      return row.count ?? 0
    },
  }
}

function getClientToken(req) {
  const raw = req.headers[CLIENT_TOKEN_HEADER] || req.get(CLIENT_TOKEN_HEADER)
  if (!raw || typeof raw !== 'string') return null
  const token = raw.trim()
  return token || null
}

efterfraganRouter.post('/', async (req, res) => {
  const clientToken = getClientToken(req)
  const municipalitySafeName =
    typeof req.body?.municipality_safe_name === 'string'
      ? canonicalMunicipalitySafeName(req.body.municipality_safe_name.trim())
      : ''

  if (!clientToken) {
    res.status(400).json({ error: 'Missing X-Client-Token header' })
    return
  }
  if (!municipalitySafeName) {
    res.status(400).json({ error: 'Missing municipality_safe_name' })
    return
  }

  try {
    const result = await recordEfterfragan(
      {
        municipalities: createMunicipalitiesLookup(),
        efterfragan: createEfterfraganStore(),
      },
      { clientToken, municipalitySafeName },
    )
    res.json(result)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})

efterfraganRouter.get('/', async (req, res) => {
  const municipalitySafeName =
    typeof req.query.municipality_safe_name === 'string'
      ? canonicalMunicipalitySafeName(req.query.municipality_safe_name.trim())
      : ''

  if (!municipalitySafeName) {
    res.status(400).json({ error: 'Missing municipality_safe_name' })
    return
  }

  try {
    const count = await countEfterfragan(
      createEfterfraganStore(),
      municipalitySafeName,
    )
    res.json({ count })
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
