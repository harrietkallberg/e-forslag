import { useState, useEffect, useCallback } from 'react'
import { supabase } from '../lib/supabase'
import { getUserId } from '../lib/userId'
import type { UserProposal } from '../types'

export function useUserProposals() {
  const [userProposals, setUserProposals] = useState<UserProposal[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const userId = getUserId()

  const fetchUserProposals = useCallback(async () => {
    try {
      setLoading(true)
      const { data, error: fetchError } = await supabase
        .from('user_proposals')
        .select('*')
        .eq('user_id', userId)
        .order('created_at', { ascending: false })

      if (fetchError) throw fetchError
      setUserProposals(data || [])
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

  const createUserProposal = useCallback(async (title: string, summary: string, municipality: string = 'goteborg') => {
    try {
      const { data, error: insertError } = await supabase
        .from('user_proposals')
        .insert({
          user_id: userId,
          title,
          summary,
          municipality,
          status: 'pending',
        })
        .select()
        .single()

      if (insertError) throw insertError

      if (data) {
        setUserProposals((prev) => [data, ...prev])
        return data
      }
    } catch (err) {
      throw err
    }
  }, [userId])

  const deleteUserProposal = useCallback(async (id: string) => {
    try {
      const { error: deleteError } = await supabase
        .from('user_proposals')
        .delete()
        .eq('id', id)
        .eq('user_id', userId)

      if (deleteError) throw deleteError

      setUserProposals((prev) => prev.filter((up) => up.id !== id))
    } catch (err) {
      throw err
    }
  }, [userId])

  return {
    userProposals,
    loading,
    error,
    createUserProposal,
    deleteUserProposal,
    refetch: fetchUserProposals,
  }
}

