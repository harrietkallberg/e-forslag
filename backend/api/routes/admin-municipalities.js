import { Router } from 'express'
import { queryRows } from '../lib/db.js'
import {
  createFailedSecretLimiter,
  listOpsMunicipalities,
  opsLimiterClientKey,
} from '../lib/opsMunicipalities.js'
import { connectKommun } from '../lib/connectKommun.js'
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
                active_url, archived_url, voting_threshold,
                voting_threshold_manually_verified
           FROM municipalities
          ORDER BY proper_name`,
      )
    },
  }
}

adminMunicipalitiesRouter.get('/', async (req, res) => {
  try {
    const result = await listOpsMunicipalities(
      {
        adminSecret: process.env.ADMIN_SECRET,
        municipalities: createOpsMunicipalitiesStore(),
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
