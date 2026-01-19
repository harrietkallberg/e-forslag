import { useState } from 'react'
import { useLikedProposals } from '../hooks/useLikedProposals'
import { useProposals } from '../hooks/useProposals'
import { useUserProposals } from '../hooks/useUserProposals'
import { ProposalCard } from '../components/ProposalCard'
import { PageTabs } from '../components/PageTabs'
import { Link } from 'react-router-dom'
import { useTheme } from '../hooks/useTheme.tsx'
import { backgrounds, getColors, radii, shadows, spacing, typography } from '../theme'
import { TOP_NAV_HEIGHT } from '../components/TopNav'

type Tab = 'gillade' | 'uppladdade' | 'hämtade'

export default function Mina() {
  const [activeTab, setActiveTab] = useState<Tab>('gillade')
  const { likedProposals, loading: likedLoading, removeLikedProposal } = useLikedProposals()
  const { proposals, loading: proposalsLoading } = useProposals()
  const { userProposals, loading: userLoading, error, deleteUserProposal } = useUserProposals()
  const { themeMode, setThemeMode } = useTheme()
  const colors = getColors(themeMode)
  
  const toggleTheme = () => {
    setThemeMode(themeMode === 'light' ? 'dark' : 'light')
  }

  const loading = likedLoading || proposalsLoading || userLoading

  const likedProposalData = likedProposals
    .map((lp) => proposals.find((p) => p.matter_id === lp.proposal_id && p.municipality === lp.municipality))
    .filter((p): p is NonNullable<typeof p> => p !== undefined)

  const handleRemoveLiked = (proposalId: string, municipality: string) => {
    if (confirm('Vill du ta bort detta förslag från dina gillade?')) {
      removeLikedProposal(proposalId, municipality)
    }
  }

  const handleDeleteUserProposal = async (id: string) => {
    if (confirm('Är du säker på att du vill ta bort detta förslag?')) {
      try {
        await deleteUserProposal(id)
      } catch (err) {
        alert('Kunde inte ta bort förslaget. Försök igen.')
      }
    }
  }

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'approved':
        return colors.accentGreen
      case 'rejected':
        return colors.accentRed
      case 'pending':
      default:
        return colors.accentAmber
    }
  }

  const getStatusText = (status: string) => {
    switch (status) {
      case 'approved':
        return 'Godkänd'
      case 'rejected':
        return 'Avslagen'
      case 'pending':
      default:
        return 'Väntar på granskning'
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
          background: backgrounds.pageSoftVertical(themeMode),
          zIndex: 0,
          pointerEvents: 'none',
        }}
      />
      <PageTabs
        tabs={[
          { id: 'gillade', label: 'Gillade' },
          { id: 'uppladdade', label: 'Uppladdade' },
          { id: 'hämtade', label: 'Hämtade' },
        ]}
        activeTab={activeTab}
        onTabChange={(tabId) => setActiveTab(tabId as Tab)}
      />
      <div style={{ position: 'relative', zIndex: 1, minHeight: '100vh', paddingTop: TOP_NAV_HEIGHT + spacing.xl + 80 }}>
        <div
          style={{
            padding: `${spacing.xl}px`,
            maxWidth: 960,
            margin: '0 auto',
            color: colors.textDefault,
            fontFamily: typography.fontFamily,
          }}
        >
          <div>
        {loading && <p style={{ padding: '12px 0' }}>Laddar...</p>}
        {error && activeTab === 'uppladdade' && (
          <p style={{ color: colors.errorText, padding: '12px 0' }}>{error}</p>
        )}

      {activeTab === 'gillade' && (
        <>
          {!loading && likedProposalData.length === 0 && (
            <div
              style={{
                padding: 48,
                textAlign: 'center',
                opacity: 0.6,
                border: `1px dashed ${colors.borderSoft}`,
                borderRadius: radii.l,
              }}
            >
              <p style={{ margin: 0 }}>Du har inga gillade förslag ännu.</p>
              <p style={{ margin: '8px 0 0', fontSize: 14 }}>
                Bläddra bland förslag på startsidan och svep åt höger för att gilla.
              </p>
            </div>
          )}

          {!loading && likedProposalData.length > 0 && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {likedProposalData.map((proposal) => (
                <div key={`${proposal.matter_id}-${proposal.municipality}`} style={{ position: 'relative' }}>
                  <ProposalCard proposal={proposal} compact />
                  <button
                    onClick={() => handleRemoveLiked(proposal.matter_id, proposal.municipality)}
                    style={{
                      position: 'absolute',
                      top: 12,
                      right: 12,
                      background: colors.errorBg,
                      color: colors.accentRed,
                      border: `1px solid ${colors.errorBorder}`,
                      borderRadius: radii.m,
                      padding: '6px 12px',
                      fontSize: 12,
                      cursor: 'pointer',
                    }}
                  >
                    Ta bort
                  </button>
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {activeTab === 'uppladdade' && (
        <>
          {!loading && userProposals.length === 0 && (
            <div
              style={{
                padding: 48,
                textAlign: 'center',
                opacity: 0.6,
                border: `1px dashed ${colors.borderSoft}`,
                borderRadius: radii.l,
              }}
            >
              <p style={{ margin: 0 }}>Du har inte skapat några förslag ännu.</p>
              <Link
                to="/uppladdning"
                style={{
                  display: 'inline-block',
                  marginTop: 16,
                  color: colors.textDefault,
                  textDecoration: 'underline',
                }}
              >
                Skapa ditt första förslag
              </Link>
            </div>
          )}

          {!loading && userProposals.length > 0 && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              {userProposals.map((proposal) => (
                <div
                  key={proposal.id}
                  style={{
                    background: colors.surfaceElevated,
                    border: `1px solid ${colors.borderSubtle}`,
                    borderRadius: radii.xl,
                    padding: 20,
                    boxShadow: shadows.softCardLight(themeMode),
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 12 }}>
                    <div style={{ flex: 1 }}>
                      <h2
                        style={{
                          margin: '0 0 8px',
                          fontSize: typography.h2.size - 6,
                          color: colors.textDefault,
                        }}
                      >
                        {proposal.title}
                      </h2>
                      {proposal.summary && (
                        <p style={{ margin: '0 0 12px', opacity: 0.8, lineHeight: 1.5 }}>{proposal.summary}</p>
                      )}
                    </div>
                    <button
                      onClick={() => handleDeleteUserProposal(proposal.id)}
                      style={{
                        background: colors.errorBg,
                        color: colors.accentRed,
                        border: `1px solid ${colors.errorBorder}`,
                        borderRadius: radii.m,
                        padding: '6px 12px',
                        fontSize: 12,
                        cursor: 'pointer',
                        marginLeft: 12,
                      }}
                    >
                      Ta bort
                    </button>
                  </div>
                  <div style={{ display: 'flex', gap: 16, alignItems: 'center', fontSize: 13, opacity: 0.7 }}>
                    <span
                      style={{
                        color: getStatusColor((proposal as any).status),
                        fontWeight: 500,
                      }}
                    >
                      Status: {getStatusText((proposal as any).status)}
                    </span>
                    <span>
                      Skapad: {new Date((proposal as any).created_at).toLocaleDateString('sv-SE')}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {activeTab === 'hämtade' && (
        <div
          style={{
            padding: 48,
            textAlign: 'center',
            opacity: 0.6,
            border: `1px dashed ${colors.borderSoft}`,
            borderRadius: radii.l,
          }}
        >
          <p style={{ margin: 0, fontSize: 16 }}>Uppdateringar kommer snart</p>
          <p style={{ margin: '8px 0 0', fontSize: 14 }}>
            Här kommer du att se kommentarer och uppdateringar på dina gillade och skapade förslag.
          </p>
        </div>
      )}
          </div>
        </div>
      </div>
    </>
  )
}


