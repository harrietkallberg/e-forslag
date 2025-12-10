import { useEffect, useMemo, useState } from 'react'
import { supabase } from '../lib/supabase'
import type { Proposal } from '../types'

type UseProposalsResult = {
  loading: boolean
  error?: string
  proposals: Proposal[]
  active: Proposal[]
  archived: Proposal[]
}

export function useProposals(): UseProposalsResult {
  const [proposals, setProposals] = useState<Proposal[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string>()

  useEffect(() => {
    let cancelled = false
    async function fetchData() {
      const { data, error: fetchError } = await supabase
        .from('proposals')
        .select('*')
        .order('created_at', { ascending: false })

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

  const { active, archived } = useMemo(() => {
    const activeItems = proposals.filter((p) => p.proposal_active)
    const archivedItems = proposals.filter((p) => !p.proposal_active)
    return { active: activeItems, archived: archivedItems }
  }, [proposals])

  return { loading, error, proposals, active, archived }
}

