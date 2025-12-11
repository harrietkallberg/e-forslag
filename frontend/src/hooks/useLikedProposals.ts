import { useState, useEffect, useCallback } from 'react'
import { supabase } from '../lib/supabase'
import { getUserId } from '../lib/userId'
import type { Proposal, LikedProposal } from '../types'

export function useLikedProposals() {
  const [likedProposals, setLikedProposals] = useState<LikedProposal[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const userId = getUserId()

  const fetchLikedProposals = useCallback(async () => {
    try {
      setLoading(true)
      const { data, error: fetchError } = await supabase
        .from('liked_proposals')
        .select('*')
        .eq('user_id', userId)
        .order('created_at', { ascending: false })

      if (fetchError) throw fetchError
      setLikedProposals(data || [])
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kunde inte hämta gillade förslag')
      console.error(err)
    } finally {
      setLoading(false)
    }
  }, [userId])

  useEffect(() => {
    fetchLikedProposals()
  }, [fetchLikedProposals])

  const addLikedProposal = useCallback(async (proposal: Proposal) => {
    try {
      const { data, error: insertError } = await supabase
        .from('liked_proposals')
        .insert({
          user_id: userId,
          proposal_id: proposal.matter_id,
          municipality: proposal.municipality,
        })
        .select()
        .single()

      if (insertError) {
        if (insertError.code === '23505') {
          return
        }
        throw insertError
      }

      if (data) {
        setLikedProposals((prev) => [data, ...prev])
      }
    } catch (err) {
      console.error('Kunde inte spara gillat förslag:', err)
    }
  }, [userId])

  const removeLikedProposal = useCallback(async (proposalId: string, municipality: string) => {
    try {
      const { error: deleteError } = await supabase
        .from('liked_proposals')
        .delete()
        .eq('user_id', userId)
        .eq('proposal_id', proposalId)
        .eq('municipality', municipality)

      if (deleteError) throw deleteError

      setLikedProposals((prev) =>
        prev.filter((lp) => lp.proposal_id !== proposalId || lp.municipality !== municipality)
      )
    } catch (err) {
      console.error('Kunde inte ta bort gillat förslag:', err)
    }
  }, [userId])

  const isLiked = useCallback((proposalId: string, municipality: string) => {
    return likedProposals.some(
      (lp) => lp.proposal_id === proposalId && lp.municipality === municipality
    )
  }, [likedProposals])

  return {
    likedProposals,
    loading,
    error,
    addLikedProposal,
    removeLikedProposal,
    isLiked,
    refetch: fetchLikedProposals,
  }
}

