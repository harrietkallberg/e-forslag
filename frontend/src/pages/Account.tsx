import { useLikedProposals } from '../hooks/useLikedProposals'
import { useUserProposals } from '../hooks/useUserProposals'
import { getUserId } from '../lib/userId'
import { useTheme } from '../hooks/useTheme.tsx'
import { backgrounds, getColors, radii, shadows, spacing, typography } from '../theme'
import { TOP_NAV_HEIGHT } from '../components/TopNav'

export default function Account() {
  const { likedProposals } = useLikedProposals()
  const { userProposals } = useUserProposals()
  const userId = getUserId()
  const { themeMode, setThemeMode } = useTheme()
  const colors = getColors(themeMode)
  
  const toggleTheme = () => {
    setThemeMode(themeMode === 'light' ? 'dark' : 'light')
  }

  return (
    <>
      {/* Theme Toggle - iOS Style Pill Switch */}
      <button
        onClick={toggleTheme}
        style={{
          position: 'fixed',
          top: spacing.lg,
          left: spacing.lg,
          zIndex: 100,
          width: 50,
          height: 28,
          borderRadius: 14,
          border: `1px solid ${colors.accentAmber}`,
          background: themeMode === 'dark' 
            ? 'hsl(38 92% 53% / 0.5)' 
            : 'hsl(38 92% 53% / 0.15)',
          backdropFilter: 'blur(20px) saturate(180%)',
          WebkitBackdropFilter: 'blur(20px) saturate(180%)',
          cursor: 'pointer',
          display: 'flex',
          alignItems: 'center',
          padding: 2,
          transition: 'all 0.3s ease',
          pointerEvents: 'auto',
          boxShadow: shadows.softCardLight(themeMode),
        }}
        title={themeMode === 'light' ? 'Växla till mörkt läge' : 'Växla till ljust läge'}
      >
        <div
          style={{
            width: 24,
            height: 24,
            borderRadius: '50%',
            background: colors.surfaceElevated,
            transform: themeMode === 'light' ? 'translateX(0)' : 'translateX(22px)',
            transition: 'transform 0.3s ease',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontSize: 12,
            color: themeMode === 'light' ? colors.textMuted : colors.accentAmber,
          }}
        >
          {themeMode === 'light' ? '☀' : '🌙'}
        </div>
      </button>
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
      <div style={{ position: 'relative', zIndex: 1, minHeight: '100vh', paddingTop: TOP_NAV_HEIGHT + spacing.xl }}>
        <div
          style={{
            padding: `${spacing.xl}px`,
            maxWidth: 960,
            margin: '0 auto',
            color: colors.textDefault,
            fontFamily: typography.fontFamily,
          }}
        >
          {/* Header in content */}
          <div style={{ textAlign: 'center', marginBottom: spacing.xxxl }}>
            <h1
              style={{
                fontSize: typography.h1.size,
                lineHeight: typography.h1.lineHeight,
                fontWeight: typography.h1.weight,
                margin: '0 0 8px',
                color: colors.textDefault,
              }}
            >
              Konto
            </h1>
            <p
              style={{
                margin: 0,
                opacity: 0.7,
                fontSize: 14,
                color: colors.textDefault,
              }}
            >
              Din användarprofil och statistik
            </p>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: spacing.xxxl }}>
            <section
          style={{
            background: colors.surfaceElevated,
            border: `1px solid ${colors.borderSubtle}`,
            borderRadius: radii.xl,
            padding: spacing.xxxl,
            boxShadow: shadows.softCardLight(themeMode),
          }}
        >
          <h2
            style={{
              fontSize: typography.h2.size - 6,
              margin: '0 0 16px',
            }}
          >
            Användarinformation
          </h2>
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
            background: colors.surfaceElevated,
            border: `1px solid ${colors.borderSubtle}`,
            borderRadius: radii.xl,
            padding: spacing.xxxl,
            boxShadow: shadows.softCardLight(themeMode),
          }}
        >
          <h2
            style={{
              fontSize: typography.h2.size - 6,
              margin: '0 0 16px',
            }}
          >
            Statistik
          </h2>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
              gap: spacing.xl,
            }}
          >
            <StatCard
              title="Gillade Förslag"
              value={likedProposals.length}
              color={colors.accentGreen}
            />
            <StatCard
              title="Mina Förslag"
              value={userProposals.length}
              color={colors.accentBlue}
            />
          </div>
        </section>

        <section
          style={{
            background: colors.surfaceElevated,
            border: `1px solid ${colors.borderSubtle}`,
            borderRadius: radii.xl,
            padding: spacing.xxxl,
            boxShadow: shadows.softCardLight(themeMode),
          }}
        >
          <h2
            style={{
              fontSize: typography.h2.size - 6,
              margin: '0 0 16px',
            }}
          >
            Inställningar
          </h2>
          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              gap: spacing.m,
              fontSize: 14,
            }}
          >
            <div style={{ fontWeight: 500, marginBottom: 4 }}>Tema</div>
            <div style={{ display: 'flex', gap: spacing.xl }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: spacing.sm }}>
                <input
                  type="radio"
                  name="theme-mode"
                  value="light"
                  checked={themeMode === 'light'}
                  onChange={() => setThemeMode('light')}
                />
                <span>Ljust läge</span>
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: spacing.sm }}>
                <input
                  type="radio"
                  name="theme-mode"
                  value="dark"
                  checked={themeMode === 'dark'}
                  onChange={() => setThemeMode('dark')}
                />
                <span>Mörkt läge</span>
              </label>
            </div>
            <p style={{ margin: 0, opacity: 0.7 }}>
              Din inställning sparas på den här enheten och används för appens tema.
            </p>
          </div>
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

