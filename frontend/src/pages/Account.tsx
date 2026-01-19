import { useLikedProposals } from '../hooks/useLikedProposals'
import { useUserProposals } from '../hooks/useUserProposals'
import { getUserId } from '../lib/userId'
import { PageHeader } from '../components/PageHeader'
import { useTheme } from '../contexts/ThemeContext'

export default function Account() {
  const { likedProposals } = useLikedProposals()
  const { userProposals } = useUserProposals()
  const userId = getUserId()
  const { colors, theme, toggleTheme } = useTheme()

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
        title="Konto"
        subtitle="Din användarprofil och statistik"
      />
      <div style={{ position: 'relative', zIndex: 1, minHeight: '100vh', paddingTop: 140 }}>
        <div style={{ padding: '24px', maxWidth: 960, margin: '0 auto', color: colors.text }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
            <section
          style={{
            background: colors.cardBackground,
            border: `1px solid ${colors.cardBorder}`,
            borderRadius: 14,
            padding: 24,
            boxShadow: `0 2px 8px ${colors.shadow}`,
          }}
        >
          <h2 style={{ fontSize: 18, margin: '0 0 16px', color: colors.text }}>Användarinformation</h2>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div>
              <span style={{ fontSize: 13, opacity: 0.7, color: colors.textSecondary }}>Användar-ID:</span>
              <span style={{ fontSize: 13, marginLeft: 8, fontFamily: 'monospace', color: colors.text }}>{userId}</span>
            </div>
            <p style={{ margin: '8px 0 0', fontSize: 13, opacity: 0.6, color: colors.textSecondary }}>
              Inloggning kommer att läggas till i framtiden
            </p>
          </div>
        </section>

        <section
          style={{
            background: colors.cardBackground,
            border: `1px solid ${colors.cardBorder}`,
            borderRadius: 14,
            padding: 24,
            boxShadow: `0 2px 8px ${colors.shadow}`,
          }}
        >
          <h2 style={{ fontSize: 18, margin: '0 0 16px', color: colors.text }}>Statistik</h2>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 16 }}>
            <StatCard
              title="Gillade Förslag"
              value={likedProposals.length}
              color="#22c55e"
              textColor={colors.text}
            />
            <StatCard
              title="Mina Förslag"
              value={userProposals.length}
              color="#3b82f6"
              textColor={colors.text}
            />
          </div>
        </section>

        <section
          style={{
            background: colors.cardBackground,
            border: `1px solid ${colors.cardBorder}`,
            borderRadius: 14,
            padding: 24,
            boxShadow: `0 2px 8px ${colors.shadow}`,
          }}
        >
          <h2 style={{ fontSize: 18, margin: '0 0 16px', color: colors.text }}>Inställningar</h2>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <div>
                <div style={{ fontSize: 15, fontWeight: 500, color: colors.text, marginBottom: 4 }}>Tema</div>
                <div style={{ fontSize: 13, color: colors.textSecondary }}>
                  {theme === 'light' ? 'Ljust tema' : 'Mörkt tema'}
                </div>
              </div>
              <button
                onClick={toggleTheme}
                style={{
                  padding: '8px 16px',
                  background: theme === 'light' ? '#0f172a' : '#f1f5f9',
                  color: theme === 'light' ? '#ffffff' : '#0f172a',
                  border: 'none',
                  borderRadius: 8,
                  cursor: 'pointer',
                  fontSize: 14,
                  fontWeight: 500,
                  transition: 'all 0.2s',
                  display: 'flex',
                  alignItems: 'center',
                  gap: 8,
                }}
                onMouseEnter={(e) => {
                  e.currentTarget.style.opacity = '0.9'
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.opacity = '1'
                }}
              >
                {theme === 'light' ? '🌙' : '☀️'}
                <span>{theme === 'light' ? 'Mörkt' : 'Ljust'}</span>
              </button>
            </div>
          </div>
            </section>
          </div>
        </div>
      </div>
    </>
  )
}

function StatCard({ title, value, color, textColor }: { title: string; value: number; color: string; textColor: string }) {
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
      <div style={{ fontSize: 13, opacity: 0.8, color: textColor }}>{title}</div>
    </div>
  )
}

