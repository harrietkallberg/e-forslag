import { useAllProposals } from '../hooks/useAllProposals'
import { ProposalCard } from '../components/ProposalCard'
import { PageHeader } from '../components/PageHeader'
import { useTheme } from '../contexts/ThemeContext'

export default function Explore() {
  const { proposals, loading, error } = useAllProposals()
  const { colors } = useTheme()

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
          background: colors.background,
          zIndex: 0,
          pointerEvents: 'none',
        }}
      />
      <PageHeader
        title="Utforska Förslag"
        subtitle="Bläddra bland förslag från alla kommuner"
      />
      <div style={{ position: 'relative', zIndex: 1, minHeight: '100vh', paddingTop: 140, paddingBottom: 24 }}>
        <div style={{ padding: '24px', maxWidth: 1400, margin: '0 auto', color: colors.text }}>
          <div>
        {loading && <p style={{ padding: '12px 0', color: colors.text, textAlign: 'center' }}>Laddar...</p>}
        {error && <p style={{ color: '#b91c1c', padding: '12px 0', textAlign: 'center' }}>Kunde inte hämta förslag: {error}</p>}

        {!loading && !error && proposals.length === 0 && (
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
          <p style={{ margin: 0 }}>Inga förslag hittades.</p>
        </div>
      )}

      {!loading && !error && proposals.length > 0 && (
        <div 
          style={{ 
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))',
            gap: 20,
            gridAutoRows: 'auto',
            alignItems: 'start',
          }}
        >
          {proposals.map((proposal) => (
            <div 
              key={`${proposal.matter_id}-${proposal.municipality}`} 
              style={{ 
                position: 'relative',
                height: '100%',
                display: 'flex',
              }}
            >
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
              <ProposalCard proposal={proposal} compact grid />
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

