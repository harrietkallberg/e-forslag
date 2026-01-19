import { Link, useLocation } from 'react-router-dom'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, radii, shadows, spacing, typography } from '../theme'

type Props = {
  children: React.ReactNode
}

export function Layout({ children }: Props) {
  const location = useLocation()
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)

  const isActive = (path: string) => location.pathname === path
  const isProposalsPage = location.pathname === '/forslag'
  const isLandingPage = location.pathname === '/'

  return (
    <div style={{ minHeight: '100vh', background: 'transparent', overflow: isProposalsPage ? 'hidden' : 'visible', fontFamily: typography.fontFamily }}>
      <main style={{ minHeight: '100vh', overflow: isProposalsPage ? 'hidden' : 'visible', height: isProposalsPage ? '100vh' : 'auto', paddingBottom: isLandingPage ? 0 : 120 }}>
        {children}
      </main>

      {!isLandingPage && (
        <nav
          style={{
            position: 'fixed',
            bottom: 32,
            left: '50%',
            transform: 'translateX(-50%)',
            width: 'calc(100% - 32px)',
            maxWidth: 600,
            height: 100,
            background: colors.surfaceGlass,
            backdropFilter: 'blur(20px) saturate(180%)',
            WebkitBackdropFilter: 'blur(20px) saturate(180%)',
            border: `1px solid ${colors.borderGlass}`,
            borderRadius: radii.nav,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: spacing.lg,
            padding: `0 ${spacing.xxxl}px`,
            zIndex: 100,
            boxShadow: shadows.softNav(themeMode),
            transition: 'background 0.3s ease, border-color 0.3s ease, box-shadow 0.3s ease',
          }}
        >
        <BottomNavLink to="/forslag" active={isActive('/forslag')} icon={<HomeIcon />} label="Flöde" themeMode={themeMode} colors={colors} />
        <BottomNavLink to="/utforska" active={isActive('/utforska')} icon={<SearchIcon />} label="Utforska" themeMode={themeMode} colors={colors} />
        
        <Link
          to="/uppladdning"
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            gap: spacing.sm,
            padding: `${spacing.md}px 24px`,
            background: colors.primary,
            color: themeMode === 'dark' ? colors.textDefault : colors.textOnPrimary,
            textDecoration: 'none',
            borderRadius: radii.xl,
            fontWeight: 500,
            transition: 'all 0.2s',
            minWidth: 90,
            height: 68,
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.background = colors.primaryHover
            e.currentTarget.style.transform = 'scale(1.05)'
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.background = colors.primary
            e.currentTarget.style.transform = 'scale(1)'
          }}
        >
          <span style={{ display: 'flex', alignItems: 'center', width: 28, height: 28, color: 'inherit' }}>
            <PlusIcon />
          </span>
          <span style={{ fontSize: 12 }}>Ladda Upp</span>
        </Link>

        <BottomNavLink to="/mina" active={isActive('/mina')} icon={<HeartIcon />} label="Mina" themeMode={themeMode} colors={colors} />
        <BottomNavLink to="/konto" active={isActive('/konto')} icon={<UserIcon />} label="Konto" themeMode={themeMode} colors={colors} />
        </nav>
      )}
    </div>
  )
}

function BottomNavLink({
  to,
  active,
  icon,
  label,
  themeMode,
  colors,
}: {
  to: string
  active: boolean
  icon: React.ReactNode
  label: string
  themeMode: 'light' | 'dark'
  colors: ReturnType<typeof getColors>
}) {
  return (
    <Link
          to={to}
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            gap: spacing.sm,
            padding: `${spacing.md}px 16px`,
            textDecoration: 'none',
            color: active ? colors.textDefault : colors.primaryMuted,
            background: active
              ? themeMode === 'dark'
                ? colors.surfaceGlassStrong
                : colors.surfaceOverlay
              : 'transparent',
            borderRadius: radii.xl,
            fontWeight: active ? 600 : 400,
            transition: 'all 0.2s',
            minWidth: 72,
            height: 68,
          }}
          onMouseEnter={(e) => {
            if (!active) {
          e.currentTarget.style.background =
                themeMode === 'dark' ? colors.surfaceGlassStrong : colors.surfaceOverlay
              e.currentTarget.style.color = colors.primaryMutedStrong
            }
          }}
          onMouseLeave={(e) => {
            if (!active) {
              e.currentTarget.style.background = 'transparent'
              e.currentTarget.style.color = colors.primaryMuted
            }
          }}
        >
      <span style={{ display: 'flex', alignItems: 'center', width: 28, height: 28, color: 'inherit' }}>
        {icon}
      </span>
      <span style={{ fontSize: 12 }}>{label}</span>
    </Link>
  )
}

function HomeIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" style={{ width: '100%', height: '100%' }}>
      <path d="M10 2L3 8V17H8V12H12V17H17V8L10 2Z" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" fill="none" />
    </svg>
  )
}

function SearchIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" style={{ width: '100%', height: '100%' }}>
      <circle cx="9" cy="9" r="6" stroke="currentColor" strokeWidth="1.5" fill="none" />
      <path d="M13.5 13.5L17 17" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

function PlusIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" style={{ width: '100%', height: '100%' }}>
      <path d="M10 4V16M4 10H16" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

function HeartIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" style={{ width: '100%', height: '100%' }}>
      <path d="M10 16.5C10 16.5 3 11.5 3 7.5C3 5.5 4.5 4 6.5 4C7.8 4 9 4.7 10 5.7C11 4.7 12.2 4 13.5 4C15.5 4 17 5.5 17 7.5C17 11.5 10 16.5 10 16.5Z" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" fill="none" />
    </svg>
  )
}

function UserIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" style={{ width: '100%', height: '100%' }}>
      <circle cx="10" cy="7" r="3" stroke="currentColor" strokeWidth="1.5" fill="none" />
      <path d="M5 17C5 14 7 12 10 12C13 12 15 14 15 17" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" fill="none" />
    </svg>
  )
}
