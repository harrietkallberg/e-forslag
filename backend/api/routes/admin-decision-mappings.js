import { Router } from 'express'
import { supabase } from '../index.js'
import {
  createFailedSecretLimiter,
  opsLimiterClientKey,
} from '../lib/opsMunicipalities.js'
import {
  getOpsDecisionWorkspace,
  upsertOpsDecisionMapping,
} from '../lib/opsDecisionMappings.js'

export const adminDecisionMappingsRouter = Router()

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
        .select('raw_decision, standardized_decision')
        .eq('municipality_safe_name', municipalitySafeName)
        .order('raw_decision')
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
    /**
     * One row, upserted. `apply_ops_decision_mapping` used to write the
     * mapping and restamp every matching Förslag in one transaction; with
     * Status computed by join there is nothing left to reapply (ADR 0009),
     * so the function is gone and this is a plain upsert.
     */
    async applyMapping(row) {
      const { error } = await supabase
        .from('decision_mappings')
        .upsert(
          {
            municipality_safe_name: row.municipality_safe_name,
            raw_decision: row.raw_decision,
            standardized_decision: row.standardized_decision,
          },
          { onConflict: 'municipality_safe_name,raw_decision' },
        )
      if (error) throw error
    },
  }
}

function opsDeps() {
  return {
    adminSecret: process.env.ADMIN_SECRET,
    store: createSupabaseOpsDecisionStore(),
    limiter: failedSecretLimiter,
  }
}

adminDecisionMappingsRouter.get('/:municipalitySafeName', async (req, res) => {
  try {
    const result = await getOpsDecisionWorkspace(opsDeps(), {
      providedSecret: getBearerToken(req),
      clientKey: opsLimiterClientKey(req),
      municipalitySafeName: req.params.municipalitySafeName,
    })
    res.status(result.status).json(result.body)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})

adminDecisionMappingsRouter.put('/:municipalitySafeName', async (req, res) => {
  try {
    const body = req.body || {}
    const rawDecision = body.raw_decision
    const standardizedDecision = body.standardized_decision
    if (typeof rawDecision !== 'string' || typeof standardizedDecision !== 'string') {
      res.status(400).json({ error: 'raw_decision and standardized_decision are required' })
      return
    }

    const result = await upsertOpsDecisionMapping(opsDeps(), {
      providedSecret: getBearerToken(req),
      clientKey: opsLimiterClientKey(req),
      municipalitySafeName: req.params.municipalitySafeName,
      rawDecision,
      standardizedDecision,
    })
    res.status(result.status).json(result.body)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
