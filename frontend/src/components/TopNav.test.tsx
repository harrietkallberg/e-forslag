import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { MunicipalityProvider } from '../contexts/MunicipalityContext'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import { TopNav } from './TopNav'

function renderTopNav() {
  return render(
    <ThemeProvider>
      <MunicipalityProvider>
        <MemoryRouter>
          <TopNav />
        </MemoryRouter>
      </MunicipalityProvider>
    </ThemeProvider>,
  )
}

describe('TopNav', () => {
  it('keeps discovery entry points', () => {
    renderTopNav()
    expect(screen.getByRole('link', { name: /flöde/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /utforska/i })).toBeInTheDocument()
  })

  it('logo goes to Startsida without clearing Hemkommun', () => {
    localStorage.setItem('hemkommun', 'falun')
    localStorage.setItem('hemkommunProper', 'Falun')

    renderTopNav()

    const logo = screen.getByRole('link', { name: /mitt förslag/i })
    expect(logo).toHaveAttribute('href', '/startsida')
    expect(localStorage.getItem('hemkommun')).toBe('falun')
  })

  it('does not expose Konto, Mina, or Uppladdning', () => {
    renderTopNav()
    expect(screen.queryByRole('link', { name: /mina/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /konto/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /ladda upp/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /uppladdning/i })).not.toBeInTheDocument()
  })
})
