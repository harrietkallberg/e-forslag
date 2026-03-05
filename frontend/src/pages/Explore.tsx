import { useProposals } from '../hooks/useProposals'
import { ProposalCard } from '../components/ProposalCard'
import { useTheme } from '../hooks/useTheme.tsx'
import { backgrounds, getColors, spacing, typography } from '../theme'
import { TOP_NAV_HEIGHT } from '../components/TopNav'

export default function Explore() {
  // Pass undefined to fetch all proposals across all municipalities
  const { proposals, loading, error } = useProposals(undefined)
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  
  const getMunicipalityName = (code: string) => {
    return code ? code.charAt(0).toUpperCase() + code.slice(1).toLowerCase() : code
  }

  return (
    <>
      <div
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background: backgrounds.pageSoftVertical(themeMode),
          zIndex: 0,
          pointerEvents: 'none',
        }}
      />
      <div
        style={{
          position: 'relative',
          zIndex: 1,
          minHeight: '100vh',
          padding: spacing.xl,
          paddingTop: TOP_NAV_HEIGHT + spacing.xl,
          color: colors.textDefault,
          fontFamily: typography.fontFamily,
        }}
      >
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
    </>
  )
}
