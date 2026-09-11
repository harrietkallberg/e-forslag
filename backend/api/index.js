import dotenv from 'dotenv'
import { fileURLToPath } from 'url'
import { dirname, join } from 'path'

const __dirname = dirname(fileURLToPath(import.meta.url))
const BACKEND_DIR = join(__dirname, '..')
const REPO_ROOT = join(BACKEND_DIR, '..')
// backend/ first, then the repo root, where `neon env pull` writes
// DATABASE_URL. dotenv never overwrites a value already set, so the
// backend-local file wins where both define a name.
dotenv.config({ path: join(BACKEND_DIR, '.env.local') })
dotenv.config({ path: join(BACKEND_DIR, '.env') })
dotenv.config({ path: join(REPO_ROOT, '.env.local') })
dotenv.config({ path: join(REPO_ROOT, '.env') })

import express from 'express'
import cors from 'cors'
import { proposalsRouter } from './routes/proposals.js'
import { municipalitiesRouter } from './routes/municipalities.js'
import { efterfraganRouter } from './routes/efterfragan.js'
import { adminSyncRouter } from './routes/admin-sync.js'
import { adminMunicipalitiesRouter } from './routes/admin-municipalities.js'
import { adminDecisionMappingsRouter } from './routes/admin-decision-mappings.js'
import { adminAmneAnnotationsRouter } from './routes/admin-amne-annotations.js'
import { adminForslagstypAnnotationsRouter } from './routes/admin-forslagstyp-annotations.js'

const PORT = Number(process.env.PORT) || 3000
// Allow common Vite dev origins (vite.config can use port 5173 or 5174 and host localhost or 127.0.0.1)
const CORS_ORIGIN = process.env.CORS_ORIGIN
  ? process.env.CORS_ORIGIN.split(',').map((s) => s.trim())
  : [
      'http://localhost:5173',
      'http://127.0.0.1:5173',
      'http://localhost:5174',
      'http://127.0.0.1:5174',
    ]

// The API is the only door to the data now (ADR 0007): no PostgREST, no anon
// key, no public read path around it.
if (!process.env.DATABASE_URL) {
  console.error('Missing DATABASE_URL. Set it in .env.local (repo root) or backend/.env.local.')
  process.exit(1)
}

const app = express()
app.use(cors({ origin: CORS_ORIGIN, credentials: false }))
app.use(express.json())

app.get('/api/health', (_req, res) => {
  res.json({ status: 'ok' })
})

app.use('/api/proposals', proposalsRouter)
app.use('/api/municipalities', municipalitiesRouter)
app.use('/api/efterfragan', efterfraganRouter)
app.use('/api/admin/sync', adminSyncRouter)
app.use('/api/admin/municipalities', adminMunicipalitiesRouter)
app.use('/api/admin/decision-mappings', adminDecisionMappingsRouter)
app.use('/api/admin/amne-annotations', adminAmneAnnotationsRouter)
app.use('/api/admin/forslagstyp-annotations', adminForslagstypAnnotationsRouter)

app.listen(PORT, () => {
  console.log(`API listening on http://localhost:${PORT}`)
})
