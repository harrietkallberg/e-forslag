import { useState, useEffect, useCallback } from 'react'
import { getUserId } from '../lib/userId'
import {
  apiUserProposals,
  apiCreateUserProposal,
  apiDeleteUserProposal,
} from '../lib/api'
import type { UserProposal } from '../types'

export function useUserProposals() {
  const [userProposals, setUserProposals] = useState<UserProposal[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const userId = getUserId()

  const fetchUserProposals = useCallback(async () => {
    try {
      setLoading(true)
      const data = await apiUserProposals(userId)
      setUserProposals((data ?? []) as UserProposal[])
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kunde inte hämta dina förslag')
      console.error(err)
    } finally {
      setLoading(false)
    }
  }, [userId])

  useEffect(() => {
    fetchUserProposals()
  }, [fetchUserProposals])

  const createUserProposal = useCallback(
    async (title: string, summary: string, municipality: string = 'goteborg') => {
      const data = await apiCreateUserProposal(userId, {
        title,
        summary,
        municipality,
      })
      if (data) {
        setUserProposals((prev) => [data as UserProposal, ...prev])
        return data as UserProposal
      }
    },
    [userId]
  )

  const deleteUserProposal = useCallback(
    async (id: string) => {
      await apiDeleteUserProposal(userId, id)
      setUserProposals((prev) => prev.filter((up) => up.id !== id))
    },
    [userId]
  )

  return {
    userProposals,
    loading,
    error,
    createUserProposal,
    deleteUserProposal,
    refetch: fetchUserProposals,
  }
}
