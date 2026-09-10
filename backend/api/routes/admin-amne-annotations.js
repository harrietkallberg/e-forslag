import { Router } from 'express'
import {
  createFailedSecretLimiter,
  opsLimiterClientKey,
} from '../lib/opsMunicipalities.js'
import {
  getNextAmneAnnotation,
  submitAmneAnnotation,
  undoAmneAnnotation,
} from '../lib/amneAnnotations.js'
import { createAmneAnnotationStore } from '../lib/amneAnnotationStore.js'

/**
 * Ämnesannotering, secret-gated like the rest of /api/admin. Every route
 * answers with the next card: `{ card: { proposal_id, title, text } | null,
 * labels, progress }`. The logic is in amneAnnotations.js; this file only
 * reads the request.
 */
export const adminAmneAnnotationsRouter = Router()

const failedSecretLimiter = createFailedSecretLimiter()

function getBearerToken(req) {
  const auth = req.get('authorization') || ''
  const m = auth.match(/^Bearer\s+(.+)$/i)
  return m ? m[1].trim() : null
}

function opsDeps() {
  return {
    adminSecret: process.env.ADMIN_SECRET,
    store: createAmneAnnotationStore(),
    limiter: failedSecretLimiter,
    random: Math.random,
  }
}

function auth(req) {
  return { providedSecret: getBearerToken(req), clientKey: opsLimiterClientKey(req) }
}

adminAmneAnnotationsRouter.get('/next', async (req, res) => {
  try {
    const result = await getNextAmneAnnotation(opsDeps(), auth(req))
    res.status(result.status).json(result.body)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})

adminAmneAnnotationsRouter.post('/', async (req, res) => {
  try {
    const result = await submitAmneAnnotation(opsDeps(), { ...auth(req), answer: req.body })
    res.status(result.status).json(result.body)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})

adminAmneAnnotationsRouter.post('/undo', async (req, res) => {
  try {
    const result = await undoAmneAnnotation(opsDeps(), auth(req))
    res.status(result.status).json(result.body)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
