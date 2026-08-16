import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { MunicipalityProvider } from '../contexts/MunicipalityContext'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import { TopNav } from './TopNav'

function renderTopNav(initialPath = '/') {
  return render(
    <ThemeProvider>
      <MunicipalityProvider>
        <MemoryRouter initialEntries={[initialPath]}>
          <TopNav />
        </MemoryRouter>
      </MunicipalityProvider>
    </ThemeProvider>,
  )
}

describe('TopNav', () => {
  it('shows Hemkommun | Hela Sverige pill, not Flöde/Utforska links', () => {
    localStorage.setItem('hemkommun', 'falun')
    localStorage.setItem('hemkommunProper', 'Falun')

    renderTopNav('/forslag/falun')

    expect(screen.getByRole('link', { name: /hela sverige/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /gå till hemkommun \(falun\)/i })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /^flöde$/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /^utforska$/i })).not.toBeInTheDocument()
  })

  it('offers inert Om projektet and Kontakt', () => {
    renderTopNav()

    expect(screen.getByText(/om projektet/i)).toBeInTheDocument()
    expect(screen.getByText(/kontakt/i)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /om projektet/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /kontakt/i })).not.toBeInTheDocument()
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

  it('does not link to the ops page', () => {
    renderTopNav()
    expect(screen.queryByRole('link', { name: /ops|fancy-cat/i })).not.toBeInTheDocument()
    expect(
      screen.queryByRole('link', { name: /fancy-cat-ops/i }),
    ).not.toBeInTheDocument()
  })
})
