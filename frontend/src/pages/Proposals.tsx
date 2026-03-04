import { useEffect } from 'react'
import { useParams } from 'react-router-dom'
import { useMunicipality } from '../contexts/MunicipalityContext'
import { useProposals } from '../hooks/useProposals'
import { useMunicipalityMap } from '../hooks/useMunicipalityMap' // You need this to find the Proper Name
import { CardStack } from '../components/CardStack'

export default function Proposals() {
  const { municipality_safe_name } = useParams()
  const { properName, setMunicipality } = useMunicipality()
  const { inSystemData, loading: mapLoading, error: mapError } = useMunicipalityMap()
  const { active, loading, error } = useProposals(municipality_safe_name)

  // Lock page scrolling while the swipe deck is visible
  useEffect(() => {
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = previousOverflow
    }
  }, [])

  useEffect(() => {
    // If we have a name in the URL, make sure the Context matches it
    if (municipality_safe_name && inSystemData.length > 0) {
      const match = inSystemData.find(m => m.safe_name === municipality_safe_name)
      if (match && match.proper_name !== properName) {
        setMunicipality(match.safe_name, match.proper_name)
      }
    }
  }, [municipality_safe_name, inSystemData, setMunicipality, properName])

  const err = error || mapError
  if (loading || mapLoading) return <p>Laddar...</p>
  if (err) return <p style={{ color: 'var(--color-error, #c00)' }}>Kunde inte hämta förslag: {err}</p>

  return (
    <div>
      <h1>{properName}sförslag</h1>
      <CardStack proposals={active} />
    </div>
  )
}