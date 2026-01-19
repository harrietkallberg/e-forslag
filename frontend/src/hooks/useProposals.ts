import { useEffect, useMemo, useState, useRef } from 'react'
import { useLocation } from 'react-router-dom'
import { supabase } from '../lib/supabase'
import { useMunicipality } from '../contexts/MunicipalityContext'
import type { Proposal } from '../types'

type UseProposalsResult = {
  loading: boolean
  error?: string
  proposals: Proposal[]
  active: Proposal[]
  archived: Proposal[]
}

export function useProposals(): UseProposalsResult {
  const location = useLocation()
  const { municipality: userMunicipality } = useMunicipality()
  const [proposals, setProposals] = useState<Proposal[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string>()

  useEffect(() => {
    const currentPathname = location.pathname
    
    // Only fetch on /forslag page
    if (currentPathname !== '/forslag') {
      setLoading(false)
      return
    }
    
    // Don't fetch if municipality is empty
    if (!userMunicipality) {
      setLoading(false)
      return
    }
    
    let cancelled = false
    setLoading(true)
    setError(undefined)
    
    async function fetchData() {
      console.log(`[useProposals] Fetching proposals for municipality: ${userMunicipality}`)
      
      const { data, error: fetchError } = await supabase
        .from('proposals')
        .select('*')
        .eq('municipality', userMunicipality)
        .order('end_date', { ascending: false})

      if (cancelled) {
        console.log(`[useProposals] Fetch cancelled for municipality: ${userMunicipality}`)
        return
      }

      if (fetchError) {
        console.error('[useProposals] Fetch error:', fetchError)
        setError(fetchError.message)
        setLoading(false)
      } else {
        const rows = data ?? []

        const activeCountFromDb = rows.filter(
          (p: Proposal) => p.voting_active == true
        ).length
        const archivedCountFromDb = rows.length - activeCountFromDb

        console.log(
          `[useProposals] Supabase returned ${rows.length} proposals for municipality='${userMunicipality}'. ` +
          `Active (voting_active=true/1): ${activeCountFromDb}, Archived: ${archivedCountFromDb}`
        )

        if (rows.length > 0) {
          console.log(
            '[useProposals] Sample rows from Supabase:',
            rows.slice(0, 5).map((p) => ({
              matter_id: p.matter_id,
              municipality: p.municipality,
              voting_active: p.voting_active,
              progress_num: p.progress_num,
            }))
          )
        }

        setProposals(rows)
        setLoading(false)
      }
    }
    fetchData()
    return () => {
      cancelled = true
    }
  }, [location.pathname, userMunicipality]) // Re-run when route or municipality changes

  const { active, archived } = useMemo(() => {
    // Treat any truthy voting_active value as active
    const activeItems = proposals.filter((p) => Boolean(p.voting_active))
    const archivedItems = proposals.filter((p) => !Boolean(p.voting_active))
    return { active: activeItems, archived: archivedItems }
  }, [proposals])

  return { loading, error, proposals, active, archived }
}

