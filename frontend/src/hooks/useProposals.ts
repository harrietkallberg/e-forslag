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
        // User municipality is the single source of truth for what to show
        .eq('municipality', userMunicipality)
        .order('end_date', { ascending: false})

      if (cancelled) return

      if (fetchError) {
        console.error(fetchError)
        setError(fetchError.message)
      } else {
        const rows = data ?? []

        // Log what we actually got back from Supabase for this municipality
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
      }
      setLoading(false)
    }
    fetchData()
    return () => {
      cancelled = true
    }
  }, [userMunicipality])

  const { active, archived } = useMemo(() => {
    // Treat any truthy voting_active value as active
    const activeItems = proposals.filter((p) => Boolean(p.voting_active))
    const archivedItems = proposals.filter((p) => !Boolean(p.voting_active))
    return { active: activeItems, archived: archivedItems }
  }, [proposals])

  return { loading, error, proposals, active, archived }
}

