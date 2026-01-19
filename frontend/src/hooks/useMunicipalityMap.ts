import { useEffect, useState } from 'react'

export type MunicipalityMapData = {
  municipality_code: number
  safe_name: string | null
  proper_name: string | null
  in_system: boolean
  path: string | null
}

type UseMunicipalityMapResult = {
  loading: boolean
  error?: string
  mapData: MunicipalityMapData[]
  inSystemData: MunicipalityMapData[]
}

export function useMunicipalityMap(): UseMunicipalityMapResult {
  const [mapData, setMapData] = useState<MunicipalityMapData[]>([])
  const [inSystemData, setInSystemData] = useState<MunicipalityMapData[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string>()

  useEffect(() => {
    let cancelled = false

    async function fetchData() {
      try {
        // Load full map data
        const mapResponse = await fetch('/municipality_map_data.json')
        if (!mapResponse.ok) {
          throw new Error(`Failed to load map data: ${mapResponse.statusText}`)
        }
        const map = await mapResponse.json()

        // Load in-system data
        const inSystemResponse = await fetch('/municipality_map_in_system.json')
        if (!inSystemResponse.ok) {
          throw new Error(`Failed to load in-system data: ${inSystemResponse.statusText}`)
        }
        const inSystem = await inSystemResponse.json()

        if (cancelled) return

        setMapData(map)
        setInSystemData(inSystem)
      } catch (err) {
        if (cancelled) return
        console.error('Error loading municipality map data:', err)
        setError(err instanceof Error ? err.message : 'Failed to load map data')
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    fetchData()

    return () => {
      cancelled = true
    }
  }, [])

  return { loading, error, mapData, inSystemData }
}

