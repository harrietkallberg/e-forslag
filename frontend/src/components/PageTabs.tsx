import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, radii, shadows, spacing } from '../theme'
import { TOP_NAV_HEIGHT } from './TopNav'

type Tab = {
  id: string
  label: string
}

type Props = {
  tabs: Tab[]
  activeTab: string
  onTabChange: (tabId: string) => void
}

export function PageTabs({ tabs, activeTab, onTabChange }: Props) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)

  return (
    <div
      style={{
        position: 'fixed',
        top: TOP_NAV_HEIGHT + spacing.md, // Below TopNav
        left: '50%',
        transform: 'translateX(-50%)',
        width: 'calc(100% - 32px)',
        maxWidth: 600,
        zIndex: 89, // Just below header (90) but above content (1)
        background: colors.surfaceGlass,
        backdropFilter: 'blur(30px) saturate(180%)',
        WebkitBackdropFilter: 'blur(30px) saturate(180%)',
        border: `1px solid ${colors.borderGlass}`,
        borderRadius: radii.nav,
        padding: spacing.xl,
        boxShadow: shadows.softNav(themeMode),
        transition: 'background 0.3s ease, border-color 0.3s ease, box-shadow 0.3s ease, backdrop-filter 0.3s ease',
        display: 'flex',
        justifyContent: 'center',
      }}
    >
      {/* Toggle container */}
      <div
        style={{
          display: 'flex',
          background: colors.surfaceOverlay,
          backdropFilter: 'blur(20px) saturate(180%)',
          WebkitBackdropFilter: 'blur(20px) saturate(180%)',
          borderRadius: radii.pill,
          padding: spacing.xs,
          gap: spacing.xs,
          width: '100%',
          maxWidth: 500,
          border: `1px solid ${colors.borderSubtle}`,
        }}
      >
        {tabs.map((tab, index) => (
          <TabButton
            key={tab.id}
            active={activeTab === tab.id}
            onClick={() => onTabChange(tab.id)}
            colors={colors}
            themeMode={themeMode}
            isFirst={index === 0}
            isLast={index === tabs.length - 1}
          >
            {tab.label}
          </TabButton>
        ))}
      </div>
    </div>
  )
}

function TabButton({
  active,
  onClick,
  children,
  colors,
  themeMode,
  isFirst,
  isLast,
}: {
  active: boolean
  onClick: () => void
  children: React.ReactNode
  colors: ReturnType<typeof getColors>
  themeMode: 'light' | 'dark'
  isFirst: boolean
  isLast: boolean
}) {
  return (
    <button
      onClick={onClick}
      style={{
        flex: 1,
        background: active ? colors.surfaceGlassStrong : 'transparent',
        backdropFilter: active ? 'blur(20px) saturate(180%)' : 'none',
        WebkitBackdropFilter: active ? 'blur(20px) saturate(180%)' : 'none',
        border: 'none',
        color: active ? colors.textDefault : colors.primaryMuted,
        padding: `${spacing.lg}px ${spacing.xl}px`,
        fontSize: active ? 16 : 14,
        fontWeight: active ? 600 : 400,
        cursor: 'pointer',
        transition: 'all 0.2s ease',
        borderRadius: isFirst && isLast
          ? radii.pill
          : isFirst
          ? `${radii.pill}px 0 0 ${radii.pill}px`
          : isLast
          ? `0 ${radii.pill}px ${radii.pill}px 0`
          : 0,
        boxShadow: active ? shadows.softCardLight(themeMode) : 'none',
      }}
    >
      {children}
    </button>
  )
}

