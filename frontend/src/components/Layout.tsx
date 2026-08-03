import { useLocation } from 'react-router-dom';
import { typography, spacing } from '../theme';
import { TopNav, TOP_NAV_HEIGHT, ThemeToggle } from './TopNav';

type Props = {
  children: React.ReactNode;
};

export function Layout({ children }: Props) {
  const location = useLocation();
  const isLandingPage = location.pathname === '/' || location.pathname === '/startsida';

  return (
    <div style={{
      minHeight: '100vh',
      background: 'transparent',
      overflow: 'auto',
      fontFamily: typography.fontFamily,
      position: 'relative',
    }}>
      {!isLandingPage && (
        <ThemeToggle style={{ position: 'absolute', top: spacing.lg, left: spacing.lg, zIndex: 1000 }} />
      )}
      {!isLandingPage && <TopNav />}

      <main style={{
        minHeight: '100vh',
        overflowX: isLandingPage ? 'hidden' : undefined,
        // When the TopNav is visible, push content down below the fixed navigation bar.
        paddingTop: !isLandingPage ? TOP_NAV_HEIGHT + spacing.xl : 0,
      }}>
        {children}
      </main>
    </div>
  );
}