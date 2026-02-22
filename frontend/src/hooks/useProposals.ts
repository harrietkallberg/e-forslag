import { useEffect, useState } from 'react'
import { apiProposals } from '../lib/api'
import type { Proposal } from '../types'

export function useProposals(municipalitySafeName?: string, limit?: number) {
  const [active, setActive] = useState<Proposal[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    async function fetchProposals() {
      setLoading(true)
      try {
        const data = await apiProposals({
          municipality_safe_name: municipalitySafeName,
          limit,
        })
        setActive((data ?? []) as Proposal[])
        setError(null)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Kunde inte hämta förslag')
      } finally {
        setLoading(false)
      }
    }
    fetchProposals()
  }, [municipalitySafeName, limit])

  return { active, loading, error, proposals: active }
}
