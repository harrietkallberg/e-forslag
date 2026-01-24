import { useState, useCallback } from 'react'
import type { Proposal, LikedProposal } from '../types'

export function useLikedProposals() {
  const [likedProposals, setLikedProposals] = useState<LikedProposal[]>([])
  const [loading] = useState(false)
  const [error] = useState<string | null>(null)

  // Simple local-only implementation:
  // - No Supabase calls
  // - Just keeps track of liked proposals in memory for this session

  const addLikedProposal = useCallback((proposal: Proposal) => {
    setLikedProposals((prev) => {
      const exists = prev.some(
        (lp) => lp.proposal_id === proposal.matter_id && lp.municipality_safe_name === proposal.municipality_safe_name
      )
      if (exists) return prev

      const newLiked: LikedProposal = {
        id: `${proposal.matter_id}-${proposal.municipality_safe_name}`,
        user_id: 'local',
        proposal_id: proposal.matter_id,
        municipality_safe_name: proposal.municipality_safe_name
      }
      return [newLiked, ...prev]
    })
  }, [])

  const removeLikedProposal = useCallback((proposalId: string, municipality: string) => {
    setLikedProposals((prev) =>
      prev.filter((lp) => lp.proposal_id !== proposalId || lp.municipality_safe_name !== municipality)
    )
  }, [])

  const isLiked = useCallback((proposalId: string, municipality: string) => {
    return likedProposals.some(
      (lp) => lp.proposal_id === proposalId && lp.municipality_safe_name === municipality
    )
  }, [likedProposals])

  return {
    likedProposals,
    loading,
    error,
    addLikedProposal,
    removeLikedProposal,
    isLiked,
    refetch: () => {},
  }
}

