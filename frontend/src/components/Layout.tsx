import { Link, useLocation } from 'react-router-dom'

type Props = {
  children: React.ReactNode
}

export function Layout({ children }: Props) {
  const location = useLocation()

  const isActive = (path: string) => location.pathname === path

  return (
    <div style={{ minHeight: '100vh', background: '#ffffff' }}>
      <aside
        style={{
          position: 'fixed',
          left: 0,
          top: 0,
          width: 240,
          height: '100vh',
          background: '#ffffff',
          borderRight: '1px solid rgba(0,0,0,0.08)',
          padding: '24px 16px',
          overflowY: 'auto',
          display: 'flex',
          flexDirection: 'column',
          gap: 8,
          zIndex: 100,
        }}
      >
        <div style={{ marginBottom: 24 }}>
          <Link
            to="/"
            style={{
              fontSize: 20,
              fontWeight: 700,
              color: '#0f172a',
              textDecoration: 'none',
              display: 'block',
            }}
          >
            Medborgarförslag
          </Link>
        </div>

        <SideNavLink to="/" active={isActive('/')} icon="🏠" label="Flöde" />
        <SideNavLink to="/utforska" active={isActive('/utforska')} icon="🔍" label="Utforska" />
        
        <Link
          to="/uppladdning"
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 12,
            padding: '12px 16px',
            background: '#0f172a',
            color: '#ffffff',
            textDecoration: 'none',
            borderRadius: 10,
            fontWeight: 500,
            marginTop: 8,
            transition: 'background 0.2s',
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.background = '#1e293b'
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.background = '#0f172a'
          }}
        >
          <span style={{ fontSize: 18 }}>+</span>
          <span>Ladda Upp</span>
        </Link>

        <SideNavLink to="/mina" active={isActive('/mina')} icon="❤" label="Mina" />
        <SideNavLink to="/konto" active={isActive('/konto')} icon="👤" label="Konto" />
      </aside>

      <main style={{ marginLeft: 240, minHeight: '100vh' }}>
        {children}
      </main>
    </div>
  )
}

function SideNavLink({
  to,
  active,
  icon,
  label,
}: {
  to: string
  active: boolean
  icon: string
  label: string
}) {
  return (
    <Link
      to={to}
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 12,
        padding: '12px 16px',
        textDecoration: 'none',
        color: active ? '#0f172a' : 'rgba(15, 23, 42, 0.7)',
        background: active ? 'rgba(15, 23, 42, 0.05)' : 'transparent',
        borderRadius: 10,
        fontWeight: active ? 600 : 400,
        transition: 'all 0.2s',
      }}
      onMouseEnter={(e) => {
        if (!active) {
          e.currentTarget.style.background = 'rgba(15, 23, 42, 0.03)'
        }
      }}
      onMouseLeave={(e) => {
        if (!active) {
          e.currentTarget.style.background = 'transparent'
        }
      }}
    >
      <span style={{ fontSize: 20 }}>{icon}</span>
      <span>{label}</span>
    </Link>
  )
}
