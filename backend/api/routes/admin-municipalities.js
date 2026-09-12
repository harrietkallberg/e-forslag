import { Router } from 'express'
import { queryRows } from '../lib/db.js'
import {
  createFailedSecretLimiter,
  listOpsMunicipalities,
  opsLimiterClientKey,
  withUnmappedLabelCount,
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

/**
 * How many raw labels each Ansluten Kommun still has unmapped, for the
 * Beslutsmappning picker. A Kommun that is not Ansluten reaches no visitor, so
 * none of its labels hides anything yet, and it counts zero.
 */
async function enrichWithUnmappedCounts(municipalities) {
  const store = createOpsDecisionStore()
  return Promise.all(
    municipalities.map(async (row) => {
      if (!row.in_system) {
        return withUnmappedLabelCount(row, 0)
      }
      const mappings = await store.listMappings(row.safe_name)
      const rawDecisions = await store.listProposalRawDecisions(row.safe_name)
      return withUnmappedLabelCount(row, unmappedRawDecisions(mappings, rawDecisions).length)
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

/**
 * End the stagings nobody confirmed, before the list is read, so what an
 * operator sees is the truth rather than a promise (ADR 0010). This hangs off
 * the listing because the repo has no scheduler and this is the one surface
 * where staging age is read; `expireStagedKommuner` is idempotent and takes
 * `now`, so a scheduled job can take it over unchanged and this dependency
 * simply stops being passed.
 *
 * Discarded and reverted are logged apart because only the first deleted
 * anything.
 */
async function expireStagings(now) {
  const { discarded, reverted } = await expireStagedKommuner(
    { store: createConnectKommunStore() },
    { now },
  )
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
}

adminMunicipalitiesRouter.get('/', async (req, res) => {
  try {
    // One gate for the whole request, inside listOpsMunicipalities — the
    // expiry sweep runs behind it, not in front of a second copy of it.
    const result = await listOpsMunicipalities(
      {
        adminSecret: process.env.ADMIN_SECRET,
        limiter: failedSecretLimiter,
        municipalities: createOpsMunicipalitiesStore(),
        expireStagings,
      },
      { providedSecret: getBearerToken(req), clientKey: opsLimiterClientKey(req) },
    )
    if (result.status !== 200) {
      res.status(result.status).json(result.body)
      return
    }
    const body = await enrichWithUnmappedCounts(result.body)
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
