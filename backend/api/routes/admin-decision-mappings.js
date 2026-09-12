import { Router } from 'express'
import {
  createFailedSecretLimiter,
  opsLimiterClientKey,
} from '../lib/opsMunicipalities.js'
import {
  getOpsDecisionWorkspace,
  listFlaggedDecisionMappings,
  previewOpsDecisionDrafts,
  saveOpsDecisionDrafts,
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

/** Run one lib call and answer with what it returns; a throw is a 500. */
function answer(handler) {
  return async (req, res) => {
    try {
      const result = await handler(req)
      res.status(result.status).json(result.body)
    } catch (err) {
      res.status(500).json({ error: err.message })
    }
  }
}

// Registered before `/:municipalitySafeName`, which would otherwise take
// "flagged" for a Kommun. No safe name can be "flagged": they all end in the
// Kommun's code.
adminDecisionMappingsRouter.get(
  '/flagged',
  answer((req) =>
    listFlaggedDecisionMappings(opsDeps(), {
      providedSecret: getBearerToken(req),
      clientKey: opsLimiterClientKey(req),
    }),
  ),
)

adminDecisionMappingsRouter.get(
  '/:municipalitySafeName',
  answer((req) =>
    getOpsDecisionWorkspace(opsDeps(), {
      providedSecret: getBearerToken(req),
      clientKey: opsLimiterClientKey(req),
      municipalitySafeName: req.params.municipalitySafeName,
    }),
  ),
)

// Granska: what the drafts would do. Reads only. The drafts are checked in the
// lib, whole, so a malformed body is a 400 naming the draft, not a 500.
adminDecisionMappingsRouter.post(
  '/:municipalitySafeName/preview',
  answer((req) =>
    previewOpsDecisionDrafts(opsDeps(), {
      providedSecret: getBearerToken(req),
      clientKey: opsLimiterClientKey(req),
      municipalitySafeName: req.params.municipalitySafeName,
      drafts: req.body?.drafts,
    }),
  ),
)

// Spara: every draft in one statement, or none (see `applyDrafts`).
adminDecisionMappingsRouter.post(
  '/:municipalitySafeName/save',
  answer((req) =>
    saveOpsDecisionDrafts(opsDeps(), {
      providedSecret: getBearerToken(req),
      clientKey: opsLimiterClientKey(req),
      municipalitySafeName: req.params.municipalitySafeName,
      drafts: req.body?.drafts,
    }),
  ),
)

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
