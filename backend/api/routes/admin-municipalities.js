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
import { unmappedRawDecisions } from '../lib/opsDecisionMappings.js'

export const adminMunicipalitiesRouter = Router()

const failedSecretLimiter = createFailedSecretLimiter()

function getBearerToken(req) {
  const auth = req.get('authorization') || ''
  const m = auth.match(/^Bearer\s+(.+)$/i)
  return m ? m[1].trim() : null
}

function createSupabaseOpsDecisionStore() {
  return {
    async listMappings(municipalitySafeName) {
      const { data, error } = await supabase
        .from('decision_mappings')
        .select('raw_decision, standardized_decision, progress_num')
        .eq('municipality_safe_name', municipalitySafeName)
      if (error) throw error
      return (data ?? []).map((row) => ({
        municipality_safe_name: municipalitySafeName,
        ...row,
      }))
    },
    async listProposalRawDecisions(municipalitySafeName) {
      const { data, error } = await supabase
        .from('proposals')
        .select('raw_decision')
        .eq('municipality_safe_name', municipalitySafeName)
      if (error) throw error
      return (data ?? []).map((row) => row.raw_decision)
    },
  }
}

async function enrichWithUnmappedFlags(rows) {
  const store = createSupabaseOpsDecisionStore()
  return Promise.all(
    rows.map(async (row) => {
      if (!row.in_system) {
        return { ...row, has_unmapped_decisions: false }
      }
      const mappings = await store.listMappings(row.safe_name)
      const rawDecisions = await store.listProposalRawDecisions(row.safe_name)
      return {
        ...row,
        has_unmapped_decisions:
          unmappedRawDecisions(mappings, rawDecisions).length > 0,
      }
    }),
  )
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
    if (result.status !== 200) {
      res.status(result.status).json(result.body)
      return
    }
    const body = await enrichWithUnmappedFlags(result.body)
    res.status(200).json(body)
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
        activeFeedPath: body.active_feed_path,
        archivedFeedPath: body.archived_feed_path,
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
