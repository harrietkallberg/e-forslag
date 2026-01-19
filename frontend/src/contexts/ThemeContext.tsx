import { createContext, useContext, useState, useEffect, ReactNode } from 'react'

export type Theme = 'light' | 'dark'

type ThemeColors = {
  background: string
  surface: string
  text: string
  textSecondary: string
  border: string
  shadow: string
  navBackground: string
  navBorder: string
  cardBackground: string
  cardBorder: string
  inputBackground: string
  inputBorder: string
}

const lightTheme: ThemeColors = {
  background: 'hsl(0, 0%, 95%)', // Slightly dark white from landing page
  surface: '#ffffff',
  text: '#0f172a',
  textSecondary: 'rgba(15, 23, 42, 0.6)',
  border: 'rgba(0, 0, 0, 0.08)',
  shadow: 'rgba(0, 0, 0, 0.1)',
  navBackground: 'rgba(255, 255, 255, 0.7)',
  navBorder: 'rgba(255, 255, 255, 0.3)',
  cardBackground: '#ffffff',
  cardBorder: 'rgba(0, 0, 0, 0.08)',
  inputBackground: '#ffffff',
  inputBorder: 'rgba(0, 0, 0, 0.1)',
}

const darkTheme: ThemeColors = {
  background: 'hsl(222, 47%, 11%)',
  surface: 'hsl(222, 47%, 15%)',
  text: '#f1f5f9',
  textSecondary: 'rgba(241, 245, 249, 0.7)',
  border: 'rgba(255, 255, 255, 0.1)',
  shadow: 'rgba(0, 0, 0, 0.3)',
  navBackground: 'rgba(15, 23, 42, 0.8)',
  navBorder: 'rgba(255, 255, 255, 0.1)',
  cardBackground: 'hsl(222, 47%, 15%)',
  cardBorder: 'rgba(255, 255, 255, 0.1)',
  inputBackground: 'hsl(222, 47%, 15%)',
  inputBorder: 'rgba(255, 255, 255, 0.2)',
}

type ThemeContextType = {
  theme: Theme
  colors: ThemeColors
  toggleTheme: () => void
  setTheme: (theme: Theme) => void
}

const ThemeContext = createContext<ThemeContextType | undefined>(undefined)

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(() => {
    const saved = localStorage.getItem('theme')
    return (saved === 'light' || saved === 'dark' ? saved : 'light') as Theme
  })

  useEffect(() => {
    localStorage.setItem('theme', theme)
    document.documentElement.setAttribute('data-theme', theme)
  }, [theme])

  const setTheme = (newTheme: Theme) => {
    setThemeState(newTheme)
  }

  const toggleTheme = () => {
    setThemeState((prev) => (prev === 'light' ? 'dark' : 'light'))
  }

  const colors = theme === 'light' ? lightTheme : darkTheme

  return (
    <ThemeContext.Provider value={{ theme, colors, toggleTheme, setTheme }}>
      {children}
    </ThemeContext.Provider>
  )
}

export function useTheme() {
  const context = useContext(ThemeContext)
  if (context === undefined) {
    throw new Error('useTheme must be used within a ThemeProvider')
  }
  return context
}

