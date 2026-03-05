import { Link, useLocation } from 'react-router-dom'
import { useTheme } from '../hooks/useTheme.tsx'
import { useMunicipality } from '../contexts/MunicipalityContext' // Added Context
import { getColors, radii, shadows, spacing } from '../theme'

export const TOP_NAV_HEIGHT = 70

/** Single pill theme toggle; use theme colours so knob matches background in light/dark. */
export function ThemeToggle({ style = {} }: { style?: React.CSSProperties }) {
  const { themeMode, setThemeMode } = useTheme()
  const colors = getColors(themeMode)
  const toggleTheme = () => setThemeMode(themeMode === 'light' ? 'dark' : 'light')
  return (
    <button
      type="button"
      onClick={toggleTheme}
      title={themeMode === 'light' ? 'Växla till mörkt läge' : 'Växla till ljust läge'}
      style={{
        width: 50,
        height: 28,
        borderRadius: 14,
        border: `1px solid ${colors.accentAmber}`,
        background: themeMode === 'dark' ? 'hsl(38 92% 53% / 0.5)' : 'hsl(38 92% 53% / 0.15)',
        cursor: 'pointer',
        display: 'flex',
        alignItems: 'center',
        padding: '2px',
        transition: 'background 0.3s ease',
        ...style,
      }}
    >
      <div
        style={{
          width: 24,
          height: 24,
          borderRadius: '50%',
          background: colors.surfaceElevated,
          transform: themeMode === 'light' ? 'translateX(0)' : 'translateX(22px)',
          transition: 'transform 0.3s cubic-bezier(0.4, 0, 0.2, 1)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          fontSize: 12,
          color: themeMode === 'light' ? colors.textMuted : colors.accentAmber,
        }}
      >
        {themeMode === 'light' ? '☀️' : '🌙'}
      </div>
    </button>
  )
}

export function TopNav() {
  const location = useLocation()
  const { themeMode } = useTheme()
  const { municipality } = useMunicipality() // Access current safe_name
  const colors = getColors(themeMode)

  /**
   * Updated isActive: 
   * Uses .startsWith() so '/forslag/stockholm' still counts as the '/forslag' tab.
   */
  const isActive = (path: string) => location.pathname.startsWith(path)

  /**
   * Dynamic Pathing:
   * If a municipality is selected, the 'Flöde' button takes you back to that specific view.
   * If not, it defaults to the base proposals route.
   */
  const flodePath = municipality ? `/forslag/${municipality}` : '/forslag'

  return (
    <nav
      style={{
        position: 'fixed',
        top: 0,
        left: 0,
        right: 0,
        height: TOP_NAV_HEIGHT,
        background: colors.surfaceGlass,
        backdropFilter: 'blur(20px) saturate(180%)',
        WebkitBackdropFilter: 'blur(20px) saturate(180%)',
        borderBottom: `1px solid ${colors.borderGlass}`,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: spacing.md,
        padding: `0 ${spacing.xxxl}px`,
        zIndex: 90,
        boxShadow: shadows.softSticky(themeMode),
        transition: 'background 0.3s ease, border-color 0.3s ease, box-shadow 0.3s ease',
      }}
    >
      {/* Dynamic 'to' path and partial match for 'active' */}
      <TopNavLink 
        to={flodePath} 
        active={isActive('/forslag')} 
        icon={<HomeIcon />} 
        label="Flöde" 
        themeMode={themeMode} 
        colors={colors} 
      />
      
      {/* Note: Ensure this matches your route for 'Utforska' (Explore.tsx) */}
      <TopNavLink 
        to="/utforska" 
        active={isActive('/utforska')} 
        icon={<SearchIcon />} 
        label="Utforska" 
        themeMode={themeMode} 
        colors={colors} 
      />
      
      <Link
        to="/uppladdning"
        style={{
          display: 'flex',
          flexDirection: 'row',
          alignItems: 'center',
          justifyContent: 'center',
          gap: spacing.sm,
          padding: `${spacing.sm}px ${spacing.lg}px`,
          background: colors.primary,
          color: themeMode === 'dark' ? colors.textDefault : colors.textOnPrimary,
          textDecoration: 'none',
          borderRadius: radii.xl,
          fontWeight: 500,
          transition: 'all 0.2s',
          fontSize: 16,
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
        <span style={{ display: 'flex', alignItems: 'center', width: 18, height: 18, color: 'inherit', flexShrink: 0 }}>
          <PlusIcon />
        </span>
        <span>Ladda Upp</span>
      </Link>

      <TopNavLink to="/mina" active={isActive('/mina')} icon={<HeartIcon />} label="Mina" themeMode={themeMode} colors={colors} />
      <TopNavLink to="/konto" active={isActive('/konto')} icon={<UserIcon />} label="Konto" themeMode={themeMode} colors={colors} />
    </nav>
  )
}

function TopNavLink({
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
        flexDirection: 'row',
        alignItems: 'center',
        justifyContent: 'center',
        gap: spacing.sm,
        padding: `${spacing.sm}px ${spacing.lg}px`,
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
        fontSize: 16,
        borderBottom: active ? `2px solid ${colors.textDefault}` : '2px solid transparent',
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
      <span style={{ display: 'flex', alignItems: 'center', width: 18, height: 18, color: 'inherit', flexShrink: 0 }}>
        {icon}
      </span>
      <span>{label}</span>
    </Link>
  )
}

function HomeIcon() { return <svg width="18" height="18" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" style={{ width: '100%', height: '100%' }}><path d="M10 2L3 8V17H8V12H12V17H17V8L10 2Z" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" fill="none" /></svg> }
function SearchIcon() { return <svg width="18" height="18" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" style={{ width: '100%', height: '100%' }}><circle cx="9" cy="9" r="6" stroke="currentColor" strokeWidth="1.5" fill="none" /><path d="M13.5 13.5L17 17" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" /></svg> }
function PlusIcon() { return <svg width="18" height="18" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" style={{ width: '100%', height: '100%' }}><path d="M10 4V16M4 10H16" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" /></svg> }
function HeartIcon() { return <svg width="18" height="18" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" style={{ width: '100%', height: '100%' }}><path d="M10 16.5C10 16.5 3 11.5 3 7.5C3 5.5 4.5 4 6.5 4C7.8 4 9 4.7 10 5.7C11 4.7 12.2 4 13.5 4C15.5 4 17 5.5 17 7.5C17 11.5 10 16.5 10 16.5Z" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" fill="none" /></svg> }
function UserIcon() { return <svg width="18" height="18" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" style={{ width: '100%', height: '100%' }}><circle cx="10" cy="7" r="3" stroke="currentColor" strokeWidth="1.5" fill="none" /><path d="M5 17C5 14 7 12 10 12C13 12 15 14 15 17" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" fill="none" /></svg> }
