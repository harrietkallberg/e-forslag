import { Router } from 'express'
import { queryRows } from '../lib/db.js'
import { buildProposalsListQuery } from '../lib/proposalsListFilter.js'
import { canonicalMunicipalitySafeName } from '../lib/municipalitySafeName.js'
import { toPublicProposal } from '../lib/toPublicProposal.js'

export const proposalsRouter = Router()

proposalsRouter.get('/', async (req, res) => {
  try {
    const municipalitySafeName = req.query.municipality_safe_name
      ? canonicalMunicipalitySafeName(req.query.municipality_safe_name)
      : req.query.municipality_safe_name
    const limit = req.query.limit ? Number(req.query.limit) : undefined

    // proposals_public returns only rows a visitor may see and computes
    // Status on read (ADR 0009/0011), so no visibility filter is left to
    // apply here — and no deep link can reach an omitted Förslag.
    const { text, values } = buildProposalsListQuery(req.query, {
      municipalitySafeName,
      limit,
    })

    res.json((await queryRows(text, values)).map(toPublicProposal))
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
