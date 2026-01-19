import { Link, useLocation } from 'react-router-dom'
import { useTheme } from '../contexts/ThemeContext'

type Props = {
  children: React.ReactNode
}

export function Layout({ children }: Props) {
  const location = useLocation()
  const { colors, theme } = useTheme()

  const isActive = (path: string) => location.pathname === path
  const isProposalsPage = location.pathname === '/forslag'
  const isLandingPage = location.pathname === '/'

  return (
    <div style={{ minHeight: '100vh', background: colors.background, overflow: isProposalsPage ? 'hidden' : 'visible' }}>
      <main style={{ minHeight: '100vh', overflow: isProposalsPage ? 'hidden' : 'visible', height: isProposalsPage ? '100vh' : 'auto', paddingTop: isLandingPage ? 0 : 140, paddingBottom: isLandingPage ? 0 : 140 }}>
        {children}
      </main>

      {!isLandingPage && (
        <nav
          style={{
            position: 'fixed',
            bottom: 16,
            left: '50%',
            transform: 'translateX(-50%)',
            width: 'calc(100% - 32px)',
            maxWidth: 1400,
            height: 100,
            background: colors.navBackground,
            backdropFilter: 'blur(20px) saturate(180%)',
            WebkitBackdropFilter: 'blur(20px) saturate(180%)',
            border: `1px solid ${colors.navBorder}`,
            borderRadius: 24,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 12,
            padding: '0 20px',
            zIndex: 100,
            boxShadow: `0 8px 32px ${colors.shadow}`,
          }}
        >
        <BottomNavLink to="/forslag" active={isActive('/forslag')} icon={<HomeIcon />} label="Flöde" colors={colors} theme={theme} />
        <BottomNavLink to="/utforska" active={isActive('/utforska')} icon={<SearchIcon />} label="Utforska" colors={colors} theme={theme} />
        
        <Link
          to="/uppladdning"
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 6,
            padding: '10px 24px',
            background: colors.text,
            color: colors.background,
            textDecoration: 'none',
            borderRadius: 16,
            fontWeight: 500,
            transition: 'all 0.2s',
            minWidth: 90,
            height: 68,
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.opacity = '0.9'
            e.currentTarget.style.transform = 'scale(1.05)'
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.opacity = '1'
            e.currentTarget.style.transform = 'scale(1)'
          }}
        >
          <span style={{ display: 'flex', alignItems: 'center', width: 28, height: 28, color: 'inherit' }}>
            <PlusIcon />
          </span>
          <span style={{ fontSize: 12 }}>Ladda Upp</span>
        </Link>

        <BottomNavLink to="/mina" active={isActive('/mina')} icon={<HeartIcon />} label="Mina" colors={colors} theme={theme} />
        <BottomNavLink to="/konto" active={isActive('/konto')} icon={<UserIcon />} label="Konto" colors={colors} theme={theme} />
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
  colors,
  theme,
}: {
  to: string
  active: boolean
  icon: React.ReactNode
  label: string
  colors: ReturnType<typeof useTheme>['colors']
  theme: 'light' | 'dark'
}) {
  return (
    <Link
      to={to}
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 6,
        padding: '10px 16px',
        textDecoration: 'none',
        color: active ? colors.text : colors.textSecondary,
        background: active ? (theme === 'light' ? 'rgba(15, 23, 42, 0.05)' : 'rgba(255, 255, 255, 0.1)') : 'transparent',
        borderRadius: 16,
        fontWeight: active ? 600 : 400,
        transition: 'all 0.2s',
        minWidth: 72,
        height: 68,
      }}
      onMouseEnter={(e) => {
        if (!active) {
          e.currentTarget.style.background = theme === 'light' ? 'rgba(15, 23, 42, 0.03)' : 'rgba(255, 255, 255, 0.05)'
          e.currentTarget.style.color = colors.text
        }
      }}
      onMouseLeave={(e) => {
        if (!active) {
          e.currentTarget.style.background = 'transparent'
          e.currentTarget.style.color = colors.textSecondary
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
