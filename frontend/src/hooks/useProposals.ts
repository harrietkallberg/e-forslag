import { useEffect, useMemo, useState } from 'react'
import { supabase } from '../lib/supabase'
import { getUserMunicipality } from '../lib/userMunicipality'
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
  const userMunicipality = getUserMunicipality()

  useEffect(() => {
    let cancelled = false
    async function fetchData() {
      const { data, error: fetchError } = await supabase
        .from('proposals')
        .select('*')
        .eq('municipality', userMunicipality)
        .order('end_date', { ascending: true, nullsFirst: false })

      if (cancelled) return

      if (fetchError) {
        console.error(fetchError)
        setError(fetchError.message)
      } else {
        console.log(`Fetched ${data?.length ?? 0} proposals for municipality: ${userMunicipality}`)
        if (data && data.length > 0) {
          const activeCount = data.filter((p: Proposal) => p.voting_active === true || p.voting_active === 1).length
          console.log(`  - Active (voting_active=true/1): ${activeCount}`)
          console.log(`  - Sample voting_active values:`, data.slice(0, 3).map((p: Proposal) => ({ 
            matter_id: p.matter_id, 
            voting_active: p.voting_active, 
            progress_num: p.progress_num 
          })))
        }
        setProposals(data ?? [])
      }
      setLoading(false)
    }
    fetchData()
    return () => {
      cancelled = true
    }
  }, [userMunicipality])

  const { active, archived } = useMemo(() => {
    // Active proposals: voting_active = true (currently collecting signatures/votes)
    // Handle both boolean true and integer 1 from Supabase
    const activeItems = proposals.filter((p) => {
      const va = p.voting_active
      return va === true || va === 1
    })
    // Archived proposals: voting_active = false or 0
    const archivedItems = proposals.filter((p) => {
      const va = p.voting_active
      return va === false || va === 0
    })
    return { active: activeItems, archived: archivedItems }
  }, [proposals])

  return { loading, error, proposals, active, archived }
}

