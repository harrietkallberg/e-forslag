import { useLocation } from 'react-router-dom'
import { typography } from '../theme'
import { TopNav } from './TopNav'

type Props = {
  children: React.ReactNode
}

export function Layout({ children }: Props) {
  const location = useLocation()
  const isProposalsPage = location.pathname === '/forslag'
  const isLandingPage = location.pathname === '/'

  return (
    <div style={{ minHeight: '100vh', background: 'transparent', overflow: isProposalsPage ? 'hidden' : 'visible', fontFamily: typography.fontFamily }}>
      {!isLandingPage && <TopNav />}
      <main style={{ 
        minHeight: '100vh', 
        overflow: isProposalsPage ? 'hidden' : 'visible', 
        height: isProposalsPage ? '100vh' : 'auto',
        paddingBottom: 0,
      }}>
        {children}
      </main>
    </div>
  )
}

