import { useProposals } from '../hooks/useProposals'
import { ProposalCard } from '../components/ProposalCard'

export default function Explore() {
  const { proposals, loading, error } = useProposals()

  const getMunicipalityName = (code: string) => {
    const names: Record<string, string> = {
      gbg: 'Göteborg',
    }
    return names[code] || code.toUpperCase()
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
        <h1 style={{ fontSize: 26, margin: '0 0 8px' }}>Utforska Förslag</h1>
        <p style={{ margin: 0, opacity: 0.7, fontSize: 14 }}>
          Bläddra bland förslag från alla kommuner
        </p>
      </header>

      <div style={{ paddingTop: 140, padding: '140px 24px 24px', maxWidth: 960, margin: '0 auto', color: '#0f172a' }}>
        {loading && <p style={{ padding: '12px 0' }}>Laddar...</p>}
        {error && <p style={{ color: '#b91c1c', padding: '12px 0' }}>Kunde inte hämta förslag: {error}</p>}

        {!loading && !error && proposals.length === 0 && (
        <div
          style={{
            padding: 48,
            textAlign: 'center',
            opacity: 0.6,
            border: '1px dashed rgba(0,0,0,0.1)',
            borderRadius: 12,
          }}
        >
          <p style={{ margin: 0 }}>Inga förslag hittades.</p>
        </div>
      )}

      {!loading && !error && proposals.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {proposals.map((proposal) => (
            <div key={`${proposal.matter_id}-${proposal.municipality}`} style={{ position: 'relative' }}>
              <div
                style={{
                  position: 'absolute',
                  top: 12,
                  right: 12,
                  background: 'rgba(15, 23, 42, 0.9)',
                  color: '#ffffff',
                  padding: '4px 10px',
                  borderRadius: 12,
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
    </>
  )
}

