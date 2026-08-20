import { Router } from 'express'
import { supabase } from '../index.js'
import { countEfterfragan, recordEfterfragan } from '../lib/efterfragan.js'
import { canonicalMunicipalitySafeName } from '../lib/municipalitySafeName.js'

export const efterfraganRouter = Router()

const CLIENT_TOKEN_HEADER = 'x-client-token'

function createSupabaseMunicipalitiesLookup() {
  return {
    async findBySafeName(safeName) {
      const { data, error } = await supabase
        .from('municipalities')
        .select('safe_name, in_system')
        .eq('safe_name', safeName)
        .maybeSingle()
      if (error) throw error
      return data
    },
  }
}

function createSupabaseEfterfraganStore() {
  return {
    async upsert(clientToken, municipalitySafeName) {
      const { error } = await supabase.from('efterfragan').upsert(
        {
          client_token: clientToken,
          municipality_safe_name: municipalitySafeName,
        },
        { onConflict: 'client_token,municipality_safe_name' },
      )
      if (error) throw error
    },
    async countDistinctTokens(municipalitySafeName) {
      const { count, error } = await supabase
        .from('efterfragan')
        .select('*', { count: 'exact', head: true })
        .eq('municipality_safe_name', municipalitySafeName)
      if (error) throw error
      return count ?? 0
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
        municipalities: createSupabaseMunicipalitiesLookup(),
        efterfragan: createSupabaseEfterfraganStore(),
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
      createSupabaseEfterfraganStore(),
      municipalitySafeName,
    )
    res.json({ count })
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
