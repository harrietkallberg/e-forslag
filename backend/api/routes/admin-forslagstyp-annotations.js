import { Router } from 'express'
import {
  createFailedSecretLimiter,
  opsLimiterClientKey,
} from '../lib/opsMunicipalities.js'
import {
  getNextForslagstypAnnotation,
  submitForslagstypAnnotation,
  undoForslagstypAnnotation,
} from '../lib/forslagstypAnnotations.js'
import { createForslagstypAnnotationStore } from '../lib/forslagstypAnnotationStore.js'

/**
 * The Förslagstyp queue, secret-gated like the rest of /api/admin. Every route
 * answers with the next card: `{ card: { proposal_id, title, text } | null,
 * labels, progress }`. The logic is in forslagstypAnnotations.js; this file
 * only reads the request.
 */
export const adminForslagstypAnnotationsRouter = Router()

const failedSecretLimiter = createFailedSecretLimiter()

function getBearerToken(req) {
  const auth = req.get('authorization') || ''
  const m = auth.match(/^Bearer\s+(.+)$/i)
  return m ? m[1].trim() : null
}

function opsDeps() {
  return {
    adminSecret: process.env.ADMIN_SECRET,
    store: createForslagstypAnnotationStore(),
    limiter: failedSecretLimiter,
  }
}

function auth(req) {
  return { providedSecret: getBearerToken(req), clientKey: opsLimiterClientKey(req) }
}

adminForslagstypAnnotationsRouter.get('/next', async (req, res) => {
  try {
    const result = await getNextForslagstypAnnotation(opsDeps(), auth(req))
    res.status(result.status).json(result.body)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})

adminForslagstypAnnotationsRouter.post('/', async (req, res) => {
  try {
    const result = await submitForslagstypAnnotation(opsDeps(), { ...auth(req), answer: req.body })
    res.status(result.status).json(result.body)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})

adminForslagstypAnnotationsRouter.post('/undo', async (req, res) => {
  try {
    const result = await undoForslagstypAnnotation(opsDeps(), auth(req))
    res.status(result.status).json(result.body)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
