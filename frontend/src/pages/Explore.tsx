import { useAllProposals } from '../hooks/useAllProposals'
import { ProposalCard } from '../components/ProposalCard'
import { PageHeader } from '../components/PageHeader'

export default function Explore() {
  const { proposals, loading, error } = useAllProposals()

  const getMunicipalityName = (code: string) => {
    const names: Record<string, string> = {
      goteborg: 'Göteborg',
    }
    return names[code] || code.toUpperCase()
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
          background: 'linear-gradient(to bottom, #ffffff 0%, #ffffff 10%, rgba(15, 23, 42, 0.05) 15%, rgba(15, 23, 42, 0.02) 20%, rgba(255, 255, 255, 1) 30%, rgba(255, 255, 255, 1) 70%, rgba(15, 23, 42, 0.02) 80%, rgba(15, 23, 42, 0.05) 85%, #ffffff 90%, #ffffff 100%)',
          zIndex: 0,
          pointerEvents: 'none',
        }}
      />
      <PageHeader
        title="Utforska Förslag"
        subtitle="Bläddra bland förslag från alla kommuner"
      />
      <div style={{ position: 'relative', zIndex: 1, minHeight: '100vh', paddingTop: 120 }}>
        <div style={{ padding: '24px', maxWidth: 960, margin: '0 auto', color: '#0f172a' }}>
          <div>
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
        </div>
      </div>
    </>
  )
}

