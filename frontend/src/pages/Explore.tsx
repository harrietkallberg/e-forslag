import { useProposals } from '../hooks/useProposals'
import { ProposalCard } from '../components/ProposalCard'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, spacing } from '../theme'

export default function Explore() {
  // Pass undefined to fetch all proposals across all municipalities
  const { proposals, loading, error } = useProposals(undefined)
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  
  const getMunicipalityName = (code: string) => {
    return code ? code.charAt(0).toUpperCase() + code.slice(1).toLowerCase() : code
  }

  return (
    <div style={{ padding: spacing.xl }}>
      {loading && <p>Laddar alla förslag...</p>}
      {error && <p style={{ color: colors.textMuted ?? '#666', marginBottom: spacing.lg }}>Kunde inte hämta förslag: {error}</p>}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: spacing.xl }}>
        {proposals.map((proposal) => (
          <div key={proposal.id} style={{ position: 'relative' }}>
            <div style={{ /* badge styles */ }}>
              {getMunicipalityName(proposal.municipality_safe_name)}
            </div>
            <ProposalCard proposal={proposal} compact />
          </div>
        ))}
      </div>
    </div>
  )
}
