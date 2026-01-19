import { useState } from 'react'
import { useLikedProposals } from '../hooks/useLikedProposals'
import { useProposals } from '../hooks/useProposals'
import { useUserProposals } from '../hooks/useUserProposals'
import { ProposalCard } from '../components/ProposalCard'
import { PageHeader } from '../components/PageHeader'
import { useTheme } from '../contexts/ThemeContext'
import { Link } from 'react-router-dom'

type Tab = 'gillade' | 'mina' | 'uppdateringar'

export default function Mina() {
  const [activeTab, setActiveTab] = useState<Tab>('gillade')
  const { likedProposals, loading: likedLoading, removeLikedProposal } = useLikedProposals()
  const { proposals, loading: proposalsLoading } = useProposals()
  const { userProposals, loading: userLoading, error, deleteUserProposal } = useUserProposals()
  const { colors } = useTheme()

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
        return '#22c55e'
      case 'rejected':
        return '#ef4444'
      case 'pending':
      default:
        return '#f59e0b'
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
          background: colors.background,
          zIndex: 0,
          pointerEvents: 'none',
        }}
      />
      <PageHeader title="Mina Förslag" 
      subtitle="Se hur det går för förslag som du gillat, laddat upp eller importerat till din kommun."
      />
      <div style={{ position: 'relative', zIndex: 1, minHeight: '100vh', paddingTop: 140 }}>
        <div style={{ padding: '24px', maxWidth: 960, margin: '0 auto', color: colors.text }}>
          <div
            style={{
              position: 'sticky',
              top: 80,
              background: colors.navBackground,
              backdropFilter: 'blur(10px)',
              border: `1px solid ${colors.navBorder}`,
              borderRadius: 14,
              padding: '16px 24px',
              boxShadow: `0 4px 12px ${colors.shadow}`,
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
              <TabButton active={activeTab === 'gillade'} onClick={() => setActiveTab('gillade')} colors={colors}>
                Gillade
              </TabButton>
              <TabButton active={activeTab === 'mina'} onClick={() => setActiveTab('mina')} colors={colors}>
                Mina Förslag
              </TabButton>
              <TabButton active={activeTab === 'uppdateringar'} onClick={() => setActiveTab('uppdateringar')} colors={colors}>
                Uppdateringar
              </TabButton>
            </div>
          </div>

          <div>
        {loading && <p style={{ padding: '12px 0', color: colors.text }}>Laddar...</p>}
        {error && activeTab === 'mina' && (
          <p style={{ color: '#b91c1c', padding: '12px 0' }}>{error}</p>
        )}

      {activeTab === 'gillade' && (
        <>
          {!loading && likedProposalData.length === 0 && (
            <div
              style={{
                padding: 48,
                textAlign: 'center',
                opacity: 0.6,
                border: `1px dashed ${colors.border}`,
                borderRadius: 12,
                color: colors.textSecondary,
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
                      background: 'rgba(239, 68, 68, 0.1)',
                      color: '#dc2626',
                      border: '1px solid rgba(239, 68, 68, 0.2)',
                      borderRadius: 8,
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
                border: `1px dashed ${colors.border}`,
                borderRadius: 12,
                color: colors.textSecondary,
              }}
            >
              <p style={{ margin: 0 }}>Du har inte skapat några förslag ännu.</p>
              <Link
                to="/uppladdning"
                style={{
                  display: 'inline-block',
                  marginTop: 16,
                  color: '#0f172a',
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
                    background: '#ffffff',
                    border: '1px solid rgba(0,0,0,0.08)',
                    borderRadius: 14,
                    padding: 20,
                    boxShadow: '0 2px 8px rgba(0,0,0,0.04)',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 12 }}>
                    <div style={{ flex: 1 }}>
                      <h2 style={{ margin: '0 0 8px', fontSize: 18, color: '#0f172a' }}>{proposal.title}</h2>
                      {proposal.summary && (
                        <p style={{ margin: '0 0 12px', opacity: 0.8, lineHeight: 1.5 }}>{proposal.summary}</p>
                      )}
                    </div>
                    <button
                      onClick={() => handleDeleteUserProposal(proposal.id)}
                      style={{
                        background: 'rgba(239, 68, 68, 0.1)',
                        color: '#dc2626',
                        border: '1px solid rgba(239, 68, 68, 0.2)',
                        borderRadius: 8,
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
                        color: getStatusColor(proposal.status),
                        fontWeight: 500,
                      }}
                    >
                      Status: {getStatusText(proposal.status)}
                    </span>
                    <span>
                      Skapad: {new Date(proposal.created_at).toLocaleDateString('sv-SE')}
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
            border: `1px dashed ${colors.border}`,
            borderRadius: 12,
            color: colors.textSecondary,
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
  colors,
}: {
  active: boolean
  onClick: () => void
  children: React.ReactNode
  colors: ReturnType<typeof useTheme>['colors']
}) {
  return (
    <button
      onClick={onClick}
      style={{
        background: 'transparent',
        border: 'none',
        borderBottom: active ? `2px solid ${colors.text}` : '2px solid transparent',
        color: active ? colors.text : colors.textSecondary,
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

