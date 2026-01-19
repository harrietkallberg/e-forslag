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
        background: colors.surfaceGlass,
        backdropFilter: 'blur(20px) saturate(180%)',
        WebkitBackdropFilter: 'blur(20px) saturate(180%)',
        borderBottom: `1px solid ${colors.borderGlass}`,
        padding: `${spacing.xxxl}px`,
        zIndex: 90,
        textAlign: 'center',
        boxShadow: shadows.softSticky(themeMode),
        fontFamily: typography.fontFamily,
        transition: 'background 0.3s ease, border-color 0.3s ease, box-shadow 0.3s ease',
      }}
    >
      <h1
        style={{
          fontSize: typography.h1.size,
          lineHeight: typography.h1.lineHeight,
          fontWeight: typography.h1.weight,
          margin: '4px 0 6px',
          color: colors.textDefault,
          transition: 'color 0.3s ease',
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
            transition: 'color 0.3s ease',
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
            transition: 'color 0.3s ease',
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
            transition: 'color 0.3s ease',
          }}
        >
          {instruction}
        </p>
      )}
    </header>
  )
}

