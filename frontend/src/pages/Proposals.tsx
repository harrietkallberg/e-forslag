import { useEffect } from 'react'
import { CardStack } from '../components/CardStack'
import { PageHeader } from '../components/PageHeader'
import { useProposals } from '../hooks/useProposals'
import { useLikedProposals } from '../hooks/useLikedProposals'
import type { Proposal, SwipeDirection } from '../types'

export default function Proposals() {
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
  const { loading, error, active } = useProposals()
  const { addLikedProposal, removeLikedProposal } = useLikedProposals()

  // Background color - can be replaced with theme system later for dark mode
  const backgroundColor = '#ffffff'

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
      <div
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background: `linear-gradient(to right, rgba(239, 68, 68, 0.45) 0%,rgba(239, 68, 68, 0.25) 10%, rgba(239, 68, 68, 0.1) 20%, ${backgroundColor} 30%, ${backgroundColor} 70%, rgba(34, 197, 94, 0.1) 80%,rgba(34, 197, 94, 0.25) 90%, rgba(34, 197, 94, 0.45) 100%)`,
          zIndex: 0,
          pointerEvents: 'none',
        }}
      />
      <PageHeader
        title="Göteborgsförslag"
        description="Rösta på aktuella förslag i din kommun."
        instruction="Svep åt höger för att gilla, åt vänster för att hoppa över."
        transparent
      />
      <div style={{ position: 'fixed', top: 200, left: 0, right: 0, bottom: 0, zIndex: 2, overflow: 'hidden' }}>
        <div style={{ height: '100%', display: 'flex', alignItems: 'flex-start', justifyContent: 'center', padding: '24px', paddingTop: '60px' }}>
          <div style={{ color: '#0f172a', width: '100%', maxWidth: 960 }}>
            {loading && <p style={{ padding: '12px 0', textAlign: 'center' }}>Laddar...</p>}
            {error && <p style={{ color: '#b91c1c', textAlign: 'center' }}>Kunde inte hämta förslag: {error}</p>}

            {!loading && !error && <CardStack proposals={active} onSwipe={handleSwipe} onUndo={handleUndo} />}
          </div>
        </div>
      </div>
    </>
  )
}
