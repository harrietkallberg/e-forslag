import { useLikedProposals } from '../hooks/useLikedProposals'
import { useUserProposals } from '../hooks/useUserProposals'
import { getUserId } from '../lib/userId'
import { PageHeader } from '../components/PageHeader'

export default function Account() {
  const { likedProposals } = useLikedProposals()
  const { userProposals } = useUserProposals()
  const userId = getUserId()

  const pendingCount = userProposals.filter((p) => p.status === 'pending').length
  const approvedCount = userProposals.filter((p) => p.status === 'approved').length
  const rejectedCount = userProposals.filter((p) => p.status === 'rejected').length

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
        title="Konto"
        subtitle="Din användarprofil och statistik"
      />
      <div style={{ position: 'relative', zIndex: 1, minHeight: '100vh', paddingTop: 120 }}>
        <div style={{ padding: '24px', maxWidth: 960, margin: '0 auto', color: '#0f172a' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
            <section
          style={{
            background: '#ffffff',
            border: '1px solid rgba(0,0,0,0.08)',
            borderRadius: 14,
            padding: 24,
            boxShadow: '0 2px 8px rgba(0,0,0,0.04)',
          }}
        >
          <h2 style={{ fontSize: 18, margin: '0 0 16px' }}>Användarinformation</h2>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div>
              <span style={{ fontSize: 13, opacity: 0.7 }}>Användar-ID:</span>
              <span style={{ fontSize: 13, marginLeft: 8, fontFamily: 'monospace' }}>{userId}</span>
            </div>
            <p style={{ margin: '8px 0 0', fontSize: 13, opacity: 0.6 }}>
              Inloggning kommer att läggas till i framtiden
            </p>
          </div>
        </section>

        <section
          style={{
            background: '#ffffff',
            border: '1px solid rgba(0,0,0,0.08)',
            borderRadius: 14,
            padding: 24,
            boxShadow: '0 2px 8px rgba(0,0,0,0.04)',
          }}
        >
          <h2 style={{ fontSize: 18, margin: '0 0 16px' }}>Statistik</h2>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 16 }}>
            <StatCard
              title="Gillade Förslag"
              value={likedProposals.length}
              color="#22c55e"
            />
            <StatCard
              title="Mina Förslag"
              value={userProposals.length}
              color="#3b82f6"
            />
            <StatCard
              title="Väntar på Granskning"
              value={pendingCount}
              color="#f59e0b"
            />
            <StatCard
              title="Godkända"
              value={approvedCount}
              color="#22c55e"
            />
            <StatCard
              title="Avslagna"
              value={rejectedCount}
              color="#ef4444"
            />
          </div>
        </section>

        <section
          style={{
            background: '#ffffff',
            border: '1px solid rgba(0,0,0,0.08)',
            borderRadius: 14,
            padding: 24,
            boxShadow: '0 2px 8px rgba(0,0,0,0.04)',
          }}
        >
          <h2 style={{ fontSize: 18, margin: '0 0 16px' }}>Inställningar</h2>
          <p style={{ margin: 0, fontSize: 14, opacity: 0.7 }}>
            Ytterligare inställningar kommer att läggas till i framtiden
          </p>
            </section>
          </div>
        </div>
      </div>
    </>
  )
}

function StatCard({ title, value, color }: { title: string; value: number; color: string }) {
  return (
    <div
      style={{
        padding: 16,
        background: `${color}10`,
        border: `1px solid ${color}30`,
        borderRadius: 10,
      }}
    >
      <div style={{ fontSize: 24, fontWeight: 600, color, marginBottom: 4 }}>{value}</div>
      <div style={{ fontSize: 13, opacity: 0.8 }}>{title}</div>
    </div>
  )
}

