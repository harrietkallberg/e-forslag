import { Link, useLocation } from 'react-router-dom'
import { useTheme } from '../hooks/useTheme.tsx'
import { useMunicipality } from '../contexts/MunicipalityContext'
import { getColors, radii, shadows, spacing } from '../theme'
import { HemkommunSwitcher } from './HemkommunSwitcher'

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
  const { hemkommun } = useMunicipality()
  const colors = getColors(themeMode)

  /**
   * Updated isActive: 
   * Uses .startsWith() so '/forslag/falun' still counts as the '/forslag' tab.
   */
  const isActive = (path: string) => location.pathname.startsWith(path)

  /**
   * Dynamic Pathing:
   * If Hemkommun is set, the 'Flöde' button takes you back to that Kommunsida.
   * If not, it defaults to the base proposals route.
   */
  const flodePath = hemkommun ? `/forslag/${hemkommun}` : '/forslag'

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
      <Link
        to="/startsida"
        style={{
          textDecoration: 'none',
          color: colors.textDefault,
          fontWeight: 700,
          fontSize: 16,
          letterSpacing: '-0.02em',
          marginRight: 'auto',
        }}
      >
        Mitt Förslag
      </Link>

      <HemkommunSwitcher />

      {/* Dynamic 'to' path and partial match for 'active' */}
      <TopNavLink 
        to={flodePath} 
        active={isActive('/forslag')} 
        icon={<HomeIcon />} 
        label="Flöde" 
        themeMode={themeMode} 
        colors={colors} 
      />
      
      <TopNavLink
        to="/utforska"
        active={isActive('/utforska')}
        icon={<SearchIcon />}
        label="Utforska"
        themeMode={themeMode}
        colors={colors}
      />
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
