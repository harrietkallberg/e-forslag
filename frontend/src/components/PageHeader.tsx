import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, shadows, spacing, typography } from '../theme'

type Props = {
  title: string
  subtitle?: string
  topLabel?: string
  description?: string
  instruction?: string
  transparent?: boolean
}

export function PageHeader({ title, subtitle, description, instruction }: Props) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)

  return (
    <header
      style={{
        position: 'fixed',
        top: 0,
        left: 0,
        right: 0,
        background: colors.surfaceBase,
        backdropFilter: 'none',
        WebkitBackdropFilter: 'none',
        borderBottom: 'none',
        padding: `${spacing.xxxl}px`,
        zIndex: 90,
        textAlign: 'center',
        boxShadow: shadows.softSticky(themeMode),
        fontFamily: typography.fontFamily,
      }}
    >
      <h1
        style={{
          fontSize: typography.h1.size,
          lineHeight: typography.h1.lineHeight,
          fontWeight: typography.h1.weight,
          margin: '4px 0 6px',
          color: colors.textDefault,
        }}
      >
        {title}
      </h1>
      {subtitle && (
        <p
          style={{
            margin: '8px 0 0',
            opacity: 0.7,
            fontSize: 14,
            color: colors.textDefault,
          }}
        >
          {subtitle}
        </p>
      )}
      {description && (
        <p
          style={{
            margin: '8px 0 0',
            opacity: 0.78,
            color: colors.textDefault,
          }}
        >
          {description}
        </p>
      )}
      {instruction && (
        <p
          style={{
            margin: '8px 0 0',
            fontSize: 13,
            opacity: 0.65,
            color: colors.textDefault,
          }}
        >
          {instruction}
        </p>
      )}
    </header>
  )
}

