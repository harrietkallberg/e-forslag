import { Router } from 'express'
import { queryRows } from '../lib/db.js'
import {
  authorizeOps,
  createFailedSecretLimiter,
  listOpsMunicipalities,
  opsLimiterClientKey,
} from '../lib/opsMunicipalities.js'
import {
  confirmKommun,
  expireStagedKommuner,
  stageKommun,
} from '../lib/connectKommun.js'
import { createConnectKommunStore } from '../lib/connectKommunStore.js'
import { createOpsDecisionStore } from '../lib/opsDecisionStore.js'
import { createOneKommunSyncRunner } from '../lib/runOneKommunSync.js'
import { unmappedRawDecisions } from '../lib/opsDecisionMappings.js'

export const adminMunicipalitiesRouter = Router()

const failedSecretLimiter = createFailedSecretLimiter()

function getBearerToken(req) {
  const auth = req.get('authorization') || ''
  const m = auth.match(/^Bearer\s+(.+)$/i)
  return m ? m[1].trim() : null
}

async function enrichWithUnmappedFlags(municipalities) {
  const store = createOpsDecisionStore()
  return Promise.all(
    municipalities.map(async (row) => {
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

function createOpsMunicipalitiesStore() {
  return {
    async listAll() {
      return queryRows(
        `SELECT municipality_code, safe_name, proper_name, in_system, base_url,
                active_url, archived_url,
                staged_at, staged_synced_at, staged_prior_in_system,
                voting_threshold, voting_threshold_manually_verified
           FROM municipalities
          ORDER BY proper_name`,
      )
    },
  }
}

adminMunicipalitiesRouter.get('/', async (req, res) => {
  try {
    const denied = authorizeOps(
      { adminSecret: process.env.ADMIN_SECRET, limiter: failedSecretLimiter },
      { providedSecret: getBearerToken(req), clientKey: opsLimiterClientKey(req) },
    )
    if (denied) {
      res.status(denied.status).json(denied.body)
      return
    }

    // End the stagings nobody confirmed before listing, so the list an
    // operator reads is the truth rather than a promise (ADR 0010). This runs
    // here because the repo has no scheduler to hang it on and this is the one
    // surface where staging age is read; `expireStagedKommuner` is idempotent
    // and takes `now`, so a scheduled job can take it over unchanged. It is
    // deliberately behind the same secret check as the listing itself.
    //
    // Discarded and reverted are logged apart because only the first deleted
    // anything.
    const { discarded, reverted } = await expireStagedKommuner({
      store: createConnectKommunStore(),
    })
    if (discarded.length > 0) {
      console.warn(
        `Discarded ${discarded.length} expired staging(s), deleting their Förslag: ` +
          discarded.join(', '),
      )
    }
    if (reverted.length > 0) {
      console.warn(
        `Reverted ${reverted.length} expired staging(s) to Ansluten, Förslag kept: ` +
          reverted.join(', '),
      )
    }

    // No limiter here: the gate above already ran, and it is the only place a
    // failed guess should be counted.
    const result = await listOpsMunicipalities(
      {
        adminSecret: process.env.ADMIN_SECRET,
        municipalities: createOpsMunicipalitiesStore(),
      },
      { providedSecret: getBearerToken(req) },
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

// Connect is two requests, because HTTP cannot wait for a human to confirm a
// Tröskel (ADR 0010). Same operator, same capability, same shared secret —
// this is one act in its two ordered halves, not a new power behind the gate.
adminMunicipalitiesRouter.post('/:safeName/connect', async (req, res) => {
  try {
    const body = req.body || {}
    const result = await stageKommun(
      {
        adminSecret: process.env.ADMIN_SECRET,
        store: createConnectKommunStore(),
        sync: createOneKommunSyncRunner(),
      },
      {
        providedSecret: getBearerToken(req),
        safeName: req.params.safeName,
        baseUrl: body.base_url,
        serviceId: body.service_id,
        activeFeedPath: body.active_feed_path,
        archivedFeedPath: body.archived_feed_path,
      },
    )
    res.status(result.status).json(result.body)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})

adminMunicipalitiesRouter.post('/:safeName/confirm', async (req, res) => {
  try {
    const body = req.body || {}
    // No sync here: confirming looks at what staging already mirrored.
    const result = await confirmKommun(
      {
        adminSecret: process.env.ADMIN_SECRET,
        store: createConnectKommunStore(),
      },
      {
        providedSecret: getBearerToken(req),
        safeName: req.params.safeName,
        troskel: body.troskel,
      },
    )
    res.status(result.status).json(result.body)
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
