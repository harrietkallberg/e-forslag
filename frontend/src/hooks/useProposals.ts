import { useEffect, useState } from 'react'
import { apiProposals } from '../lib/api'
import type { Proposal } from '../types'

export function useProposals(
  municipalitySafeName?: string,
  limit?: number,
  includeAvslutade = false,
) {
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
          ...(includeAvslutade ? { include_avslutade: true } : {}),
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
  }, [municipalitySafeName, limit, includeAvslutade])

  return { active, loading, error, proposals: active }
}
