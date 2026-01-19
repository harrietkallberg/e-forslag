import { useTheme } from '../contexts/ThemeContext'

type Props = {
  title: string
  subtitle?: string
  topLabel?: string
  description?: string
  instruction?: string
  transparent?: boolean
}

export function PageHeader({ title, subtitle, description, instruction, transparent = false }: Props) {
  const { colors } = useTheme()
  
  return (
    <header
      style={{
        position: 'fixed',
        top: 16,
        left: '50%',
        transform: 'translateX(-50%)',
        width: 'calc(100% - 32px)',
        maxWidth: 1400,
        background: transparent 
          ? 'transparent' 
          : colors.navBackground,
        backdropFilter: transparent ? 'none' : 'blur(20px) saturate(180%)',
        WebkitBackdropFilter: transparent ? 'none' : 'blur(20px) saturate(180%)',
        border: transparent ? 'none' : `1px solid ${colors.navBorder}`,
        borderRadius: 24,
        padding: '24px',
        zIndex: 90,
        textAlign: 'center',
        boxShadow: transparent ? 'none' : `0 8px 32px ${colors.shadow}`,
      }}
    >
      <h1 style={{ fontSize: 36, margin: '4px 0 6px' , color: colors.text }}>
        {title}
      </h1>
      {subtitle && (
        <p style={{ margin: '8px 0 0', opacity: 0.7, fontSize: 14, color: colors.textSecondary }}>{subtitle}</p>
      )}
      {description && (
        <p style={{ margin: '8px 0 0', opacity: 0.78, color: colors.textSecondary }}>{description}</p>
      )}
      {instruction && (
        <p style={{ margin: '8px 0 0', fontSize: 13, opacity: 0.65, color: colors.textSecondary }}>{instruction}</p>
      )}
    </header>
  )
}

