import dotenv from 'dotenv'
import { fileURLToPath } from 'url'
import { dirname, join } from 'path'

const __dirname = dirname(fileURLToPath(import.meta.url))
// Load backend/.env.local when running from backend/ (api/index.js is in api/)
dotenv.config({ path: join(__dirname, '..', '.env.local') })
dotenv.config({ path: join(__dirname, '..', '.env') })

import express from 'express'
import cors from 'cors'
import { createClient } from '@supabase/supabase-js'
import { proposalsRouter } from './routes/proposals.js'
import { municipalitiesRouter } from './routes/municipalities.js'
import { efterfraganRouter } from './routes/efterfragan.js'
import { adminSyncRouter } from './routes/admin-sync.js'
import { adminMunicipalitiesRouter } from './routes/admin-municipalities.js'
import { adminDecisionMappingsRouter } from './routes/admin-decision-mappings.js'

const SUPABASE_URL = process.env.SUPABASE_URL
const SUPABASE_SERVICE_ROLE_KEY = process.env.SUPABASE_SERVICE_ROLE_KEY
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

if (!SUPABASE_URL || !SUPABASE_SERVICE_ROLE_KEY) {
  console.error('Missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY. Set them in backend/.env.local (or .env).')
  process.exit(1)
}

export const supabase = createClient(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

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

app.listen(PORT, () => {
  console.log(`API listening on http://localhost:${PORT}`)
})
