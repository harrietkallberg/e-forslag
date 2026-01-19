import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { ThemeProvider } from './hooks/useTheme.tsx'
import { MunicipalityProvider } from './contexts/MunicipalityContext'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      <MunicipalityProvider>
        <App />
      </MunicipalityProvider>
    </ThemeProvider>
  </StrictMode>,
)
