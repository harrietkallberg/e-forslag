import { CardStack } from '../components/CardStack'
import { useProposals } from '../hooks/useProposals'

export default function Proposals() {
  const { loading, error, active } = useProposals()

  return (
    <div style={{ padding: 24, maxWidth: 960, margin: '0 auto', color: '#0f172a', background: '#ffffff' }}>
      <header style={{ marginBottom: 16 }}>
        <p style={{ letterSpacing: 0.6, fontSize: 12, opacity: 0.7, margin: 0 }}>Göteborgs Stad</p>
        <h1 style={{ fontSize: 26, margin: '4px 0 6px' }}>Medborgarförslag</h1>
        <p style={{ margin: 0, opacity: 0.78 }}>Bläddra bland aktuella förslag i din kommun.</p>
      </header>

      {loading && <p style={{ padding: '12px 0' }}>Laddar...</p>}
      {error && <p style={{ color: '#b91c1c' }}>Kunde inte hämta förslag: {error}</p>}

      {!loading && !error && <CardStack proposals={active} />}
    </div>
  )
}
