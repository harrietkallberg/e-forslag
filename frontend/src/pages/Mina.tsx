import { useState } from 'react'
import { useLikedProposals } from '../hooks/useLikedProposals'
import { useProposals } from '../hooks/useProposals'
import { useUserProposals } from '../hooks/useUserProposals'
import { ProposalCard } from '../components/ProposalCard'
import { PageHeader } from '../components/PageHeader'
import { Link } from 'react-router-dom'
import { useTheme } from '../hooks/useTheme.tsx'
import { backgrounds, getColors, radii, shadows, spacing, typography } from '../theme'

type Tab = 'gillade' | 'mina' | 'uppdateringar'

export default function Mina() {
  const [activeTab, setActiveTab] = useState<Tab>('gillade')
  const { likedProposals, loading: likedLoading, removeLikedProposal } = useLikedProposals()
  const { proposals, loading: proposalsLoading } = useProposals()
  const { userProposals, loading: userLoading, error, deleteUserProposal } = useUserProposals()
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)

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
      <PageHeader title="Mina Förslag" 
      subtitle="Se hur det går för förslag som du gillat, laddat upp eller importerat till din kommun."
      />
      <div style={{ position: 'relative', zIndex: 1, minHeight: '100vh', paddingTop: 120 }}>
        <div
          style={{
            padding: `${spacing.xxxl}px`,
            maxWidth: 960,
            margin: '0 auto',
            color: colors.textDefault,
            fontFamily: typography.fontFamily,
          }}
        >
          <div
            style={{
              position: 'sticky',
              top: 80,
              background: colors.surfaceElevated,
              border: `1px solid ${colors.borderSubtle}`,
              borderRadius: radii.xl,
              padding: `${spacing.xl}px ${spacing.xxxl}px`,
              boxShadow: shadows.softCardLight(themeMode),
              zIndex: 10,
              marginBottom: 24,
            }}
          >
            <div
              style={{
                display: 'flex',
                gap: 8,
                justifyContent: 'center',
              }}
            >
              <TabButton active={activeTab === 'gillade'} onClick={() => setActiveTab('gillade')}>
                Gillade
              </TabButton>
              <TabButton active={activeTab === 'mina'} onClick={() => setActiveTab('mina')}>
                Mina Förslag
              </TabButton>
              <TabButton active={activeTab === 'uppdateringar'} onClick={() => setActiveTab('uppdateringar')}>
                Uppdateringar
              </TabButton>
            </div>
          </div>

          <div>
        {loading && <p style={{ padding: '12px 0' }}>Laddar...</p>}
        {error && activeTab === 'mina' && (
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

      {activeTab === 'mina' && (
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

      {activeTab === 'uppdateringar' && (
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

function TabButton({
  active,
  onClick,
  children,
}: {
  active: boolean
  onClick: () => void
  children: React.ReactNode
}) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)

  return (
    <button
      onClick={onClick}
      style={{
        background: 'transparent',
        border: 'none',
        borderBottom: active ? `2px solid ${colors.textDefault}` : '2px solid transparent',
        color: active ? colors.textDefault : colors.primaryMuted,
        padding: '12px 16px',
        fontSize: 14,
        fontWeight: active ? 600 : 400,
        cursor: 'pointer',
        transition: 'all 0.2s',
      }}
    >
      {children}
    </button>
  )
}

