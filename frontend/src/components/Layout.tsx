import { useLocation } from 'react-router-dom';
import { typography, spacing, colors } from '../theme'; // Adjust imports to your setup
import { useTheme } from '../hooks/useTheme';
import { TopNav, TOP_NAV_HEIGHT } from './TopNav';

type Props = {
  children: React.ReactNode;
};

export function Layout({ children }: Props) {
  const location = useLocation();
  // Get theme state from your hook
  const { themeMode, setThemeMode } = useTheme(); 
  const toggleTheme = () => setThemeMode(themeMode === 'light' ? 'dark' : 'light')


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
      
      {/* Theme Toggle - Fixed in the upper left across all pages */}
      <button
        onClick={toggleTheme}
        style={{
          position: 'absolute', 
          top: spacing.lg, 
          left: spacing.lg, 
          zIndex: 1000, // Higher z-index to stay above the map/cards
          width: 50, 
          height: 28, 
          borderRadius: 14, 
          border: `1px solid ${colors.accentAmber}`,
          background: themeMode === 'dark' ? 'hsl(38 92% 53% / 0.5)' : 'hsl(38 92% 53% / 0.15)',
          cursor: 'pointer', 
          display: 'flex', 
          alignItems: 'center', 
          padding: '2px',
          transition: 'background 0.3s ease',
        }}
      >
        <div style={{
          width: 24, 
          height: 24, 
          borderRadius: '50%', 
          background: colors.surfaceElevated,
          transform: themeMode === 'light' ? 'translateX(0)' : 'translateX(22px)',
          transition: 'transform 0.3s cubic-bezier(0.4, 0, 0.2, 1)',
          display: 'flex', 
          alignItems: 'center', 
          justifyContent: 'center', 
          fontSize: 12
        }}>
          {themeMode === 'light' ? '☀️' : '🌙'}
        </div>
      </button>

      {!isLandingPage && <TopNav />}
      
      <main style={{ 
        minHeight: '100vh', 
        overflow: isProposalsPage ? 'hidden' : 'auto', 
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