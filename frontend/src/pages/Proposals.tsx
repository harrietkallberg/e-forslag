import { useEffect } from 'react'
import { useParams } from 'react-router-dom'
import { useMunicipality } from '../contexts/MunicipalityContext'
import { useProposals } from '../hooks/useProposals'
import { useMunicipalityMap } from '../hooks/useMunicipalityMap'
import { ProposalCard } from '../components/ProposalCard'
import { useTheme } from '../hooks/useTheme.tsx'
import { backgrounds, getColors, spacing, typography } from '../theme'

export default function Proposals() {
  const { municipality_safe_name } = useParams()
  const { properName, setMunicipality } = useMunicipality()
  const { inSystemData, loading: mapLoading, error: mapError } = useMunicipalityMap()
  const { active, loading, error } = useProposals(municipality_safe_name)
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)

  useEffect(() => {
    if (municipality_safe_name && inSystemData.length > 0) {
      const match = inSystemData.find(m => m.safe_name === municipality_safe_name)
      if (match && match.proper_name !== properName) {
        setMunicipality(match.safe_name, match.proper_name)
      }
    }
  }, [municipality_safe_name, inSystemData, setMunicipality, properName])

  const err = error || mapError
  if (loading || mapLoading) return <p style={{ color: colors.textDefault }}>Laddar...</p>
  if (err) return <p style={{ color: colors.errorText ?? '#c00' }}>Kunde inte hämta förslag: {err}</p>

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
      <div style={{ position: 'relative', zIndex: 1, minHeight: '100vh', color: colors.textDefault, fontFamily: typography.fontFamily }}>
        <h1 style={{ padding: spacing.xl, margin: 0 }}>{properName}sförslag</h1>
        {active.length === 0 ? (
          <p style={{ padding: `0 ${spacing.xl}px`, color: colors.textMuted }}>Inga aktiva förslag just nu.</p>
        ) : (
          <ul
            style={{
              listStyle: 'none',
              margin: 0,
              padding: `0 ${spacing.xl}px ${spacing.xxxl}px`,
              display: 'flex',
              flexDirection: 'column',
              gap: spacing.xl,
              maxWidth: 920,
            }}
          >
            {active.map((proposal) => (
              <li key={proposal.id}>
                <ProposalCard proposal={proposal} compact />
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  )
}
