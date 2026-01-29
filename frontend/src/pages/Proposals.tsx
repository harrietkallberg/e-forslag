// src/pages/Proposals.tsx
import { useParams } from 'react-router-dom'
import { useMunicipality } from '../contexts/MunicipalityContext'
import { useProposals } from '../hooks/useProposals'
import { CardStack } from '../components/CardStack'

export default function Proposals() {
  const { municipality_safe_name } = useParams()
  
  // USE THE CONTEXT - Not the map hook
  const { properName, setMunicipality } = useMunicipality()
  
  // FETCH CARDS - The hook uses the URL parameter
  const { active, loading } = useProposals(municipality_safe_name)
  console.log("active", active)
  return (
    <div>
      {/* Now we use properName directly from the Context */}
      <h1>{properName}sförslag</h1>
      <CardStack proposals={active} />
    </div>
  )
}