import { Link } from 'react-router-dom'
import { useTheme } from '../hooks/useTheme.tsx'
import { brand, getColors, shadows, spacing } from '../theme'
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
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)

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
        justifyContent: 'space-between',
        gap: spacing.lg,
        padding: `0 ${spacing.xxxl}px`,
        zIndex: 90,
        boxShadow: shadows.softSticky(themeMode),
        transition: 'background 0.3s ease, border-color 0.3s ease, box-shadow 0.3s ease',
        fontFamily: brand.font,
        color: brand.plum,
      }}
    >
      <Link
        to="/startsida"
        style={{
          textDecoration: 'none',
          color: brand.plum,
          fontWeight: 700,
          fontSize: 20,
          letterSpacing: '-0.02em',
        }}
      >
        Mitt Förslag
      </Link>

      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 18,
          fontSize: 14,
        }}
      >
        <HemkommunSwitcher />
        <span style={{ opacity: 0.9 }}>Om projektet</span>
        <span style={{ opacity: 0.9 }}>Kontakt</span>
      </div>
    </nav>
  )
}
