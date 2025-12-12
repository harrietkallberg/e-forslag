type Props = {
  title: string
  subtitle?: string
  topLabel?: string
  description?: string
  instruction?: string
  transparent?: boolean
}

export function PageHeader({ title, subtitle, topLabel, description, instruction, transparent = false }: Props) {
  return (
    <header
      style={{
        position: 'fixed',
        top: 40,
        left: 0,
        right: 0,
        background: transparent ? 'transparent' : '#ffffff',
        borderBottom: transparent ? 'none' : '1px solid rgba(0,0,0,0.08)',
        padding: '24px',
        zIndex: 90,
        textAlign: 'center',
      }}
    >
      {topLabel && (
        <p style={{ letterSpacing: 0.6, fontSize: 12, opacity: 0.7, margin: 0 }}>{topLabel}</p>
      )}
      <h1 style={{ fontSize: 26, margin: topLabel ? '4px 0 6px' : subtitle ? '0 0 8px' : 0, color: '#0f172a' }}>
        {title}
      </h1>
      {subtitle && (
        <p style={{ margin: 0, opacity: 0.7, fontSize: 14, color: '#0f172a' }}>{subtitle}</p>
      )}
      {description && (
        <p style={{ margin: 0, opacity: 0.78, color: '#0f172a' }}>{description}</p>
      )}
      {instruction && (
        <p style={{ margin: '8px 0 0', fontSize: 13, opacity: 0.65, color: '#0f172a' }}>{instruction}</p>
      )}
    </header>
  )
}

