import { useEffect } from 'react'
import { CardStack } from '../components/CardStack'
import { useProposals } from '../hooks/useProposals'
import { useLikedProposals } from '../hooks/useLikedProposals'
import { useMunicipality } from '../contexts/MunicipalityContext'
import type { Proposal, SwipeDirection } from '../types'
import { useTheme } from '../hooks/useTheme.tsx'
import { backgrounds, getColors, shadows, spacing, typography } from '../theme'
import { TOP_NAV_HEIGHT } from '../components/TopNav'

// Municipality name mappings for display
const municipalityNames: Record<string, string> = {
  goteborg: 'Göteborg',
  falun: 'Falun',
  boden: 'Boden',
  pitea: 'Piteå',
  orust: 'Orust',
  // Add more as needed
}

function getMunicipalityDisplayName(code: string): string {
  return municipalityNames[code.toLowerCase()] || code.charAt(0).toUpperCase() + code.slice(1)
}

export default function Proposals() {
  const { themeMode, setThemeMode } = useTheme()
  const colors = getColors(themeMode)
  
  const toggleTheme = () => {
    setThemeMode(themeMode === 'light' ? 'dark' : 'light')
  }
  // Disable scrolling on html/body when this component mounts
  useEffect(() => {
    const html = document.documentElement
    const body = document.body
    
    // Store original overflow values
    const originalHtmlOverflow = html.style.overflow
    const originalBodyOverflow = body.style.overflow
    
    // Disable scrolling
    html.style.overflow = 'hidden'
    body.style.overflow = 'hidden'
    
    // Restore scrolling when component unmounts
    return () => {
      html.style.overflow = originalHtmlOverflow
      body.style.overflow = originalBodyOverflow
    }
  }, [])
  const { municipality: userMunicipality } = useMunicipality()
  const { loading, error, active } = useProposals()
  const { addLikedProposal, removeLikedProposal } = useLikedProposals()
  const municipalityDisplayName = getMunicipalityDisplayName(userMunicipality)

  const handleSwipe = (proposal: Proposal, direction: SwipeDirection) => {
    if (direction === 'right') {
      addLikedProposal(proposal)
    }
  }

  const handleUndo = (proposal: Proposal, direction: SwipeDirection) => {
    if (direction === 'right') {
      removeLikedProposal(proposal.matter_id, proposal.municipality)
    }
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
          background: backgrounds.proposalsSwipe(themeMode),
          zIndex: 0,
          pointerEvents: 'none',
        }}
      />
      <div style={{ position: 'fixed', top: TOP_NAV_HEIGHT + spacing.xl, left: 0, right: 0, bottom: 0, zIndex: 2, overflow: 'hidden', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'flex-start', paddingTop: spacing.xxxl }}>
        <div
          style={{
            width: '100%',
            maxWidth: 960,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            fontFamily: typography.fontFamily,
            color: colors.textDefault,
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
              {municipalityDisplayName}sförslag
            </h1>
            <p
              style={{
                margin: 0,
                opacity: 0.7,
                fontSize: 14,
                color: colors.textDefault,
              }}
            >
              Rösta på aktuella förslag i din kommun.
            </p>
          </div>
          {loading && <p style={{ padding: '12px 0', textAlign: 'center' }}>Laddar...</p>}
          {error && (
            <p style={{ color: colors.errorText, textAlign: 'center' }}>
              Kunde inte hämta förslag: {error}
            </p>
          )}

          {!loading && !error && <CardStack proposals={active} onSwipe={handleSwipe} onUndo={handleUndo} />}
        </div>
      </div>
    </>
  )
}
