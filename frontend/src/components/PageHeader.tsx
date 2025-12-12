type Props = {
  title: string
  subtitle?: string
  topLabel?: string
  description?: string
  instruction?: string
  transparent?: boolean
}

export function PageHeader({ title, subtitle, description, instruction, transparent = false }: Props) {
  return (
    <header
      style={{
        position: 'fixed',
        top: 0,
        left: 0,
        right: 0,
        background: transparent 
          ? 'transparent' 
          : 'rgba(255, 255, 255, 0.7)',
        backdropFilter: transparent ? 'none' : 'blur(20px) saturate(180%)',
        WebkitBackdropFilter: transparent ? 'none' : 'blur(20px) saturate(180%)',
        borderBottom: transparent ? 'none' : '1px solid rgba(255, 255, 255, 0.3)',
        padding: '24px',
        zIndex: 90,
        textAlign: 'center',
        boxShadow: transparent ? 'none' : '0 4px 16px rgba(0, 0, 0, 0.05)',
      }}
    >
      <h1 style={{ fontSize: 36, margin: '4px 0 6px' , color: '#0f172a' }}>
        {title}
      </h1>
      {subtitle && (
        <p style={{ margin: '8px 0 0', opacity: 0.7, fontSize: 14, color: '#0f172a' }}>{subtitle}</p>
      )}
      {description && (
        <p style={{ margin: '8px 0 0', opacity: 0.78, color: '#0f172a' }}>{description}</p>
      )}
      {instruction && (
        <p style={{ margin: '8px 0 0', fontSize: 13, opacity: 0.65, color: '#0f172a' }}>{instruction}</p>
      )}
    </header>
  )
}

