import { useEffect, useState } from 'react'
import { supabase } from '../lib/supabase'
import type { Proposal } from '../types'

// The hook now takes the safeName directly
export function useProposals(municipalitySafeName?: string, limit?: number) {
  const [active, setActive] = useState<Proposal[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    async function fetchProposals() {
      // If no municipality is provided (e.g., on the Explore page), 
      // we might want to fetch all or return empty.
      setLoading(true)
      
      let query = supabase
        .from('proposals')
        .select('*')
        .eq('voting_active', true)

      if (municipalitySafeName) {
        query = query.eq('municipality_safe_name', municipalitySafeName)
      }

      if (limit) {
        query = query.limit(limit)
      }

      const { data, error: fetchError } = await query

      if (fetchError) {
        setError(fetchError.message)
      } else {
        setActive(data || [])
      }
      setLoading(false)
    }

    fetchProposals()
  }, [municipalitySafeName, limit]) // Re-run if the name in the URL changes

  return { active, loading, error, proposals: active }
}