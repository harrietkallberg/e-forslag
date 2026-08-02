import { useEffect, useState } from 'react'
import { apiMunicipalities } from '../lib/api'
import type { MunicipalityMapData } from '../types'

export function useMunicipalityMap() {
  const [mapData, setMapData] = useState<MunicipalityMapData[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    async function fetchMunicipalities() {
      try {
        setLoading(true)
        setError(null)
        const data = await apiMunicipalities()
        const formatted = ((data ?? []) as Record<string, unknown>[]).map((m) => ({
          municipality_code: m.municipality_code as number,
          in_system: m.in_system as boolean,
          proper_name: m.proper_name as string,
          safe_name: m.safe_name as string,
          path: (m.path as string) ?? null,
          lamnalank: (m.lamnalank as string | null | undefined) ?? null,
        }))
        setMapData(formatted)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Kunde inte hämta kartdata')
      } finally {
        setLoading(false)
      }
    }
    fetchMunicipalities()
  }, [])

  return {
    mapData,
    inSystemData: mapData.filter((m) => m.in_system),
    loading,
    error,
  }
}
