import { createContext, useContext, useState, useEffect, ReactNode } from 'react'
import { getUserMunicipality, setUserMunicipality as setStorageMunicipality } from '../lib/userMunicipality'

type MunicipalityContextType = {
  municipality: string
  setMunicipality: (municipality: string, inSystemData: Array<{ safe_name: string | null }>) => { success: boolean; error?: string }
}

const MunicipalityContext = createContext<MunicipalityContextType | undefined>(undefined)

export function MunicipalityProvider({ children }: { children: ReactNode }) {
  const [municipality, setMunicipalityState] = useState<string>(() => getUserMunicipality())

  // Sync with localStorage on mount
  useEffect(() => {
    setMunicipalityState(getUserMunicipality())
  }, [])

  const setMunicipality = (newMunicipality: string, inSystemData: Array<{ safe_name: string | null }>) => {
    // Check if municipality is in system
    const isInSystem = inSystemData.some(
      (m) => m.safe_name?.toLowerCase() === newMunicipality.toLowerCase()
    )

    if (!isInSystem) {
      return {
        success: false,
        error: `Kommunen "${newMunicipality}" finns inte i vårt system ännu. Vänligen välj en annan kommun.`
      }
    }

    // Set in state and localStorage
    setMunicipalityState(newMunicipality)
    setStorageMunicipality(newMunicipality)
    return { success: true }
  }

  return (
    <MunicipalityContext.Provider value={{ municipality, setMunicipality }}>
      {children}
    </MunicipalityContext.Provider>
  )
}

export function useMunicipality() {
  const context = useContext(MunicipalityContext)
  if (context === undefined) {
    throw new Error('useMunicipality must be used within a MunicipalityProvider')
  }
  return context
}

