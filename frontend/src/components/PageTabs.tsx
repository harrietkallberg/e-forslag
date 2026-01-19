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
        backdropFilter: 'blur(20px) saturate(180%)',
        WebkitBackdropFilter: 'blur(20px) saturate(180%)',
        border: `1px solid ${colors.borderGlass}`,
        borderRadius: radii.nav,
        padding: `${spacing.xl}px ${spacing.xs}px`,
        boxShadow: shadows.softNav(themeMode),
        transition: 'background 0.3s ease, border-color 0.3s ease, box-shadow 0.3s ease',
      }}
    >
      <div
        style={{
          display: 'flex',
          gap: spacing.m,
          justifyContent: 'center',
        }}
      >
        {tabs.map((tab) => (
          <TabButton
            key={tab.id}
            active={activeTab === tab.id}
            onClick={() => onTabChange(tab.id)}
            colors={colors}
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
}: {
  active: boolean
  onClick: () => void
  children: React.ReactNode
  colors: ReturnType<typeof getColors>
}) {
  return (
    <button
      onClick={onClick}
      style={{
        background: 'transparent',
        border: 'none',
        borderBottom: active ? `2px solid ${colors.textDefault}` : '2px solid transparent',
        color: active ? colors.textDefault : colors.primaryMuted,
        padding: `${spacing.lg}px ${spacing.xl}px`,
        fontSize: 14,
        fontWeight: active ? 600 : 400,
        cursor: 'pointer',
        transition: 'all 0.3s ease',
      }}
    >
      {children}
    </button>
  )
}

