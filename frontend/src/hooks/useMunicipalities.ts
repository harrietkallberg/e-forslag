import { useEffect, useState } from 'react'
import { supabase } from '../lib/supabase'

type UseMunicipalitiesResult = {
  loading: boolean
  error?: string
  municipalities: string[]
}

export function useMunicipalities(): UseMunicipalitiesResult {
  const [municipalities, setMunicipalities] = useState<string[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string>()

  useEffect(() => {
    let cancelled = false
    async function fetchData() {
      const { data, error: fetchError } = await supabase
        .from('proposals')
        .select('municipality')
        .order('municipality', { ascending: true })

      if (cancelled) return

      if (fetchError) {
        console.error(fetchError)
        setError(fetchError.message)
      } else {
        // Get unique municipalities
        const unique = Array.from(new Set((data ?? []).map((p) => p.municipality).filter(Boolean)))
        setMunicipalities(unique)
      }
      setLoading(false)
    }
    fetchData()
    return () => {
      cancelled = true
    }
  }, [])

  return { loading, error, municipalities }
}

