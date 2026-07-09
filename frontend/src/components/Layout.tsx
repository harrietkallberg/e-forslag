import { useLocation } from 'react-router-dom';
import { typography, spacing } from '../theme';
import { TopNav, TOP_NAV_HEIGHT, ThemeToggle } from './TopNav';

type Props = {
  children: React.ReactNode;
};

export function Layout({ children }: Props) {
  const location = useLocation();
  const isProposalsPage = location.pathname.startsWith('/forslag');
  const isLandingPage = location.pathname === '/';

  return (
    <div style={{ 
      minHeight: '100vh', 
      background: 'transparent', 
      overflow: isProposalsPage ? 'hidden' : 'auto', 
      fontFamily: typography.fontFamily,
      position: 'relative' 
    }}>
      {!isLandingPage && (
        <ThemeToggle style={{ position: 'absolute', top: spacing.lg, left: spacing.lg, zIndex: 1000 }} />
      )}
      {!isLandingPage && <TopNav />}
      
      <main style={{ 
        minHeight: '100vh', 
        overflowX: isLandingPage || isProposalsPage ? 'hidden' : undefined,
        overflowY: isProposalsPage ? 'hidden' : 'auto',
        height: isProposalsPage ? '100vh' : 'auto',
        // When the TopNav is visible, push content down so titles and the swipe deck
        // start below the fixed navigation bar.
        paddingTop: !isLandingPage ? TOP_NAV_HEIGHT + spacing.xl : 0,
      }}>
        {children}
      </main>
    </div>
  );
}