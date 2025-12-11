import { CardStack } from '../components/CardStack'
import { useProposals } from '../hooks/useProposals'
import { useLikedProposals } from '../hooks/useLikedProposals'
import type { Proposal, SwipeDirection } from '../types'

export default function Proposals() {
  const { loading, error, active } = useProposals()
  const { addLikedProposal, removeLikedProposal } = useLikedProposals()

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
      <header
        style={{
          position: 'fixed',
          top: 0,
          left: 240,
          right: 0,
          background: '#ffffff',
          borderBottom: '1px solid rgba(0,0,0,0.08)',
          padding: '24px',
          zIndex: 90,
          textAlign: 'center',
        }}
      >
        <p style={{ letterSpacing: 0.6, fontSize: 12, opacity: 0.7, margin: 0 }}>Göteborgs Stad</p>
        <h1 style={{ fontSize: 26, margin: '4px 0 6px' }}>Medborgarförslag</h1>
        <p style={{ margin: 0, opacity: 0.78 }}>Bläddra bland aktuella förslag i din kommun.</p>
        <p style={{ margin: '8px 0 0', fontSize: 13, opacity: 0.65 }}>
          Svep åt höger för att gilla, åt vänster för att hoppa över
        </p>
      </header>

      <div
        style={{
          position: 'absolute',
          left: 240,
          right: 0,
          top: 0,
          bottom: 0,
          background: 'linear-gradient(to right, rgba(239, 68, 68, 0.25) 0%, rgba(239, 68, 68, 0.1) 20%, rgba(255, 255, 255, 1) 30%, rgba(255, 255, 255, 1) 70%, rgba(34, 197, 94, 0.1) 80%, rgba(34, 197, 94, 0.25) 100%)',
          zIndex: 0,
        }}
      />
      <div
        style={{
          paddingTop: 180,
          padding: '180px 24px 24px',
          position: 'relative',
          zIndex: 1,
        }}
      >
        <div style={{ maxWidth: 960, margin: '0 auto', color: '#0f172a' }}>
          {loading && <p style={{ padding: '12px 0' }}>Laddar...</p>}
          {error && <p style={{ color: '#b91c1c' }}>Kunde inte hämta förslag: {error}</p>}

          {!loading && !error && <CardStack proposals={active} onSwipe={handleSwipe} onUndo={handleUndo} />}
        </div>
      </div>
    </>
  )
}
