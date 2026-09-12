import { Router } from 'express'
import {
  createFailedSecretLimiter,
  opsLimiterClientKey,
} from '../lib/opsMunicipalities.js'
import {
  getOpsDecisionWorkspace,
  upsertOpsDecisionMapping,
} from '../lib/opsDecisionMappings.js'
import { createOpsDecisionStore } from '../lib/opsDecisionStore.js'

export const adminDecisionMappingsRouter = Router()

const failedSecretLimiter = createFailedSecretLimiter()

function getBearerToken(req) {
  const auth = req.get('authorization') || ''
  const m = auth.match(/^Bearer\s+(.+)$/i)
  return m ? m[1].trim() : null
}

function opsDeps() {
  return {
    adminSecret: process.env.ADMIN_SECRET,
    store: createOpsDecisionStore(),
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
    // Optional (ADR 0015). Absent leaves the row's Utfall alone while its
    // Status stays Beslut fattat; null says the label states no outcome.
    const utfall = 'utfall' in body ? body.utfall : undefined
    if (utfall != null && typeof utfall !== 'string') {
      res.status(400).json({ error: 'utfall must be a string or null' })
      return
    }

    const result = await upsertOpsDecisionMapping(opsDeps(), {
      providedSecret: getBearerToken(req),
      clientKey: opsLimiterClientKey(req),
      municipalitySafeName: req.params.municipalitySafeName,
      rawDecision,
      standardizedDecision,
      utfall,
    })
    res.status(result.status).json(result.body)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
