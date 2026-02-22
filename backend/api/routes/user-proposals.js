import { Router } from 'express'
import { supabase } from '../index.js'

export const userProposalsRouter = Router()

const USER_ID_HEADER = 'x-user-id'

function getUserId(req) {
  const id = req.headers[USER_ID_HEADER] || req.get(USER_ID_HEADER)
  if (!id) {
    return null
  }
  return id.trim()
}

/** Map DB row (municipality) to frontend shape (municipality_safe_name) */
function toUserProposal(row) {
  if (!row) return row
  const { municipality, ...rest } = row
  return { ...rest, municipality_safe_name: municipality ?? row.municipality_safe_name }
}

userProposalsRouter.get('/', async (req, res) => {
  const userId = getUserId(req)
  if (!userId) {
    res.status(400).json({ error: 'Missing X-User-Id header' })
    return
  }
  try {
    const { data, error } = await supabase
      .from('user_proposals')
      .select('*')
      .eq('user_id', userId)
      .order('created_at', { ascending: false })

    if (error) {
      res.status(500).json({ error: error.message })
      return
    }
    res.json((data ?? []).map(toUserProposal))
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})

userProposalsRouter.post('/', async (req, res) => {
  const userId = getUserId(req)
  if (!userId) {
    res.status(400).json({ error: 'Missing X-User-Id header' })
    return
  }
  const { title, summary, municipality = 'goteborg' } = req.body || {}
  if (!title || !summary) {
    res.status(400).json({ error: 'title and summary are required' })
    return
  }
  try {
    const { data, error } = await supabase
      .from('user_proposals')
      .insert({
        user_id: userId,
        title: String(title).trim(),
        summary: String(summary).trim(),
        municipality: String(municipality).trim() || 'goteborg',
        status: 'pending',
      })
      .select()
      .single()

    if (error) {
      res.status(500).json({ error: error.message })
      return
    }
    res.status(201).json(toUserProposal(data))
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})

userProposalsRouter.delete('/:id', async (req, res) => {
  const userId = getUserId(req)
  if (!userId) {
    res.status(400).json({ error: 'Missing X-User-Id header' })
    return
  }
  const { id } = req.params
  if (!id) {
    res.status(400).json({ error: 'Missing id' })
    return
  }
  try {
    const { error } = await supabase
      .from('user_proposals')
      .delete()
      .eq('id', id)
      .eq('user_id', userId)

    if (error) {
      res.status(500).json({ error: error.message })
      return
    }
    res.status(204).send()
  } catch (err) {
    res.status(500).json({ error: err.message })
  }
})
