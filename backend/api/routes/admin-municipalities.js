import { Router } from 'express'
import { supabase } from '../index.js'
import {
  createFailedSecretLimiter,
  listOpsMunicipalities,
  opsLimiterClientKey,
} from '../lib/opsMunicipalities.js'
import { connectKommun } from '../lib/connectKommun.js'
import { createSupabaseConnectKommunStore } from '../lib/connectKommunStore.js'
import { createOneKommunSyncRunner } from '../lib/runOneKommunSync.js'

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
          'municipality_code, safe_name, proper_name, in_system, base_url, active_url, archived_url, voting_threshold, voting_threshold_manually_verified',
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
        clientKey: opsLimiterClientKey(req),
      },
    )
    res.status(result.status).json(result.body)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})

adminMunicipalitiesRouter.post('/:safeName/connect', async (req, res) => {
  try {
    const body = req.body || {}
    const manualThreshold = body.voting_threshold
    const result = await connectKommun(
      {
        adminSecret: process.env.ADMIN_SECRET,
        store: createSupabaseConnectKommunStore(supabase),
        sync: createOneKommunSyncRunner(),
      },
      {
        providedSecret: getBearerToken(req),
        safeName: req.params.safeName,
        baseUrl: body.base_url,
        serviceId: body.service_id,
        manualVotingThreshold:
          manualThreshold == null || manualThreshold === ''
            ? null
            : Number(manualThreshold),
        votingThresholdManuallyVerified: body.voting_threshold_manually_verified === true,
      },
    )
    res.status(result.status).json(result.body)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
