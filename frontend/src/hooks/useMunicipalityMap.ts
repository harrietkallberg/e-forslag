import { useEffect, useState } from 'react'
import { supabase } from '../lib/supabase'
import type { MunicipalityMapData } from '../types'

export function useMunicipalityMap() {
  const [mapData, setMapData] = useState<MunicipalityMapData[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    async function fetchFromSupabase() {
      try {
        setLoading(true)
        setError(null)
        
        const { data, error: supabaseError } = await supabase
          .from('municipalities_public')
          .select('municipality_code, in_system, proper_name, safe_name, coordinates')

        if (supabaseError) throw supabaseError

        const formatted = (data || []).map(m => ({
          municipality_code: m.municipality_code,
          in_system: m.in_system,
          proper_name: m.proper_name,
          safe_name: m.safe_name,
          path: m.coordinates // Syncing DB 'coordinates' to the 'path' property
        }))

        setMapData(formatted)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Kunde inte hämta kartdata')
      } finally {
        setLoading(false)
      }
    }
    fetchFromSupabase()
  }, [])

  return { 
    mapData, 
    inSystemData: mapData.filter(m => m.in_system), 
    loading,
    error 
  }
}