import { Router } from 'express'
import { supabase } from '../index.js'
import {
  createFailedSecretLimiter,
  listOpsMunicipalities,
} from '../lib/opsMunicipalities.js'

export const adminMunicipalitiesRouter = Router()

const failedSecretLimiter = createFailedSecretLimiter()

function getBearerToken(req) {
  const auth = req.get('authorization') || ''
  const m = auth.match(/^Bearer\s+(.+)$/i)
  return m ? m[1].trim() : null
}

function createSupabaseOpsMunicipalitiesStore() {
  return {
    async listAll() {
      const { data, error } = await supabase
        .from('municipalities')
        .select(
          'municipality_code, safe_name, proper_name, in_system, base_url, active_url, archived_url',
        )
        .order('proper_name')
      if (error) throw error
      return data ?? []
    },
  }
}

adminMunicipalitiesRouter.get('/', async (req, res) => {
  try {
    const result = await listOpsMunicipalities(
      {
        adminSecret: process.env.ADMIN_SECRET,
        municipalities: createSupabaseOpsMunicipalitiesStore(),
        limiter: failedSecretLimiter,
      },
      {
        providedSecret: getBearerToken(req),
        clientKey: req.ip || req.socket?.remoteAddress || 'unknown',
      },
    )
    res.status(result.status).json(result.body)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
