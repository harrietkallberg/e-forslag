import { Router } from 'express'
import { supabase } from '../index.js'
import {
  applyVisitorVisibleFilter,
  visitorVisibleRows,
  votingActiveOnly,
} from '../lib/proposalsListFilter.js'
import { canonicalMunicipalitySafeName } from '../lib/municipalitySafeName.js'
import { toPublicProposal } from '../lib/toPublicProposal.js'

export const proposalsRouter = Router()

proposalsRouter.get('/', async (req, res) => {
  try {
    const municipalitySafeName = req.query.municipality_safe_name
      ? canonicalMunicipalitySafeName(req.query.municipality_safe_name)
      : req.query.municipality_safe_name
    const limit = req.query.limit ? Number(req.query.limit) : undefined

    let query = supabase.from('proposals').select('*')

    if (votingActiveOnly(req.query)) {
      query = query.eq('voting_active', true)
    }

    if (municipalitySafeName) {
      query = query.eq('municipality_safe_name', municipalitySafeName)
    }
    query = applyVisitorVisibleFilter(query)
    if (limit != null && limit > 0) {
      query = query.limit(limit)
    }

    const { data, error } = await query

    if (error) {
      res.status(500).json({ error: error.message })
      return
    }
    res.json(visitorVisibleRows(data ?? []).map(toPublicProposal))
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})