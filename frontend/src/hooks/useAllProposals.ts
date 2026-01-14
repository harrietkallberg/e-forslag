import { useEffect, useState } from 'react'
import { supabase } from '../lib/supabase'
import type { Proposal } from '../types'

type UseAllProposalsResult = {
  loading: boolean
  error?: string
  proposals: Proposal[]
}

// Fetch all proposals (no municipality or active filter), ordered by end_date
export function useAllProposals(): UseAllProposalsResult {
  const [proposals, setProposals] = useState<Proposal[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string>()

  useEffect(() => {
    let cancelled = false
    async function fetchData() {
      const { data, error: fetchError } = await supabase
        .from('proposals')
        .select('*')
        .order('end_date', { ascending: true, nullsFirst: false })

      if (cancelled) return

      if (fetchError) {
        console.error(fetchError)
        setError(fetchError.message)
      } else {
        setProposals(data ?? [])
      }
      setLoading(false)
    }
    fetchData()
    return () => {
      cancelled = true
    }
  }, [])

  return { loading, error, proposals }
}


