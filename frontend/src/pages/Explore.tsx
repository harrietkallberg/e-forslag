import { useAllProposals } from '../hooks/useAllProposals'
import { ProposalCard } from '../components/ProposalCard'
import { useTheme } from '../hooks/useTheme.tsx'
import { backgrounds, getColors, radii, shadows, spacing, typography } from '../theme'
import { TOP_NAV_HEIGHT } from '../components/TopNav'

export default function Explore() {
  const { proposals, loading, error } = useAllProposals()
  const { themeMode, setThemeMode } = useTheme()
  const colors = getColors(themeMode)
  
  const toggleTheme = () => {
    setThemeMode(themeMode === 'light' ? 'dark' : 'light')
  }

  const getMunicipalityName = (code: string) => {
    // Simple capitalization: first letter uppercase, rest lowercase
    return code ? code.charAt(0).toUpperCase() + code.slice(1).toLowerCase() : code
  }

  return (
    <>
      {/* Theme Toggle - iOS Style Pill Switch */}
      <button
        onClick={toggleTheme}
        style={{
          position: 'fixed',
          top: spacing.lg,
          left: spacing.lg,
          zIndex: 100,
          width: 50,
          height: 28,
          borderRadius: 14,
          border: `1px solid ${colors.accentAmber}`,
          background: themeMode === 'dark' 
            ? 'hsl(38 92% 53% / 0.5)' 
            : 'hsl(38 92% 53% / 0.15)',
          backdropFilter: 'blur(20px) saturate(180%)',
          WebkitBackdropFilter: 'blur(20px) saturate(180%)',
          cursor: 'pointer',
          display: 'flex',
          alignItems: 'center',
          padding: 2,
          transition: 'all 0.3s ease',
          pointerEvents: 'auto',
          boxShadow: shadows.softCardLight(themeMode),
        }}
        title={themeMode === 'light' ? 'Växla till mörkt läge' : 'Växla till ljust läge'}
      >
        <div
          style={{
            width: 24,
            height: 24,
            borderRadius: '50%',
            background: colors.surfaceElevated,
            transform: themeMode === 'light' ? 'translateX(0)' : 'translateX(22px)',
            transition: 'transform 0.3s ease',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontSize: 12,
            color: themeMode === 'light' ? colors.textMuted : colors.accentAmber,
          }}
        >
          {themeMode === 'light' ? '☀' : '🌙'}
        </div>
      </button>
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
      <div style={{ position: 'relative', zIndex: 1, minHeight: '100vh', paddingTop: TOP_NAV_HEIGHT + spacing.xl }}>
        <div
          style={{
            padding: `${spacing.xl}px`,
            maxWidth: 1200,
            margin: '0 auto',
            color: colors.textDefault,
            fontFamily: typography.fontFamily,
          }}
        >
          {/* Header in content */}
          <div style={{ textAlign: 'center', marginBottom: spacing.xxxl }}>
            <h1
              style={{
                fontSize: typography.h1.size,
                lineHeight: typography.h1.lineHeight,
                fontWeight: typography.h1.weight,
                margin: '0 0 8px',
                color: colors.textDefault,
              }}
            >
              Utforska Förslag
            </h1>
            <p
              style={{
                margin: 0,
                opacity: 0.7,
                fontSize: 14,
                color: colors.textDefault,
              }}
            >
              Bläddra bland förslag från alla kommuner
            </p>
          </div>
          <div>
        {loading && <p style={{ padding: '12px 0' }}>Laddar...</p>}
        {error && (
          <p style={{ color: colors.errorText, padding: '12px 0' }}>
            Kunde inte hämta förslag: {error}
          </p>
        )}

        {!loading && !error && proposals.length === 0 && (
        <div
          style={{
            padding: 48,
            textAlign: 'center',
            opacity: 0.6,
            border: `1px dashed ${colors.borderSoft}`,
            borderRadius: radii.l,
          }}
        >
          <p style={{ margin: 0 }}>Inga förslag hittades.</p>
        </div>
      )}

      {!loading && !error && proposals.length > 0 && (
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))',
            gap: spacing.xl,
          }}
        >
          {proposals.map((proposal) => (
            <div
              key={`${proposal.matter_id}-${proposal.municipality}`}
              style={{ position: 'relative' }}
            >
              <div
                style={{
                  position: 'absolute',
                  top: 12,
                  right: 12,
                  background: colors.primary,
                  color: themeMode === 'dark' ? colors.textDefault : colors.textOnPrimary,
                  padding: '4px 10px',
                  borderRadius: radii.l,
                  fontSize: 11,
                  fontWeight: 500,
                  zIndex: 1,
                }}
              >
                {getMunicipalityName(proposal.municipality)}
              </div>
              <ProposalCard proposal={proposal} compact />
            </div>
          ))}
        </div>
      )}
          </div>
        </div>
      </div>
    </>
  )
}

