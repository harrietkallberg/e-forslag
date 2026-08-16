import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { AppRoutes } from './App'
import { MunicipalityProvider } from './contexts/MunicipalityContext'
import { ThemeProvider } from './hooks/useTheme.tsx'

function renderPath(path: string) {
  return render(
    <ThemeProvider>
      <MunicipalityProvider>
        <MemoryRouter initialEntries={[path]}>
          <AppRoutes />
        </MemoryRouter>
      </MunicipalityProvider>
    </ThemeProvider>,
  )
}

describe('ops route', () => {
  it('mounts /fancy-cat-ops without visitor nav', () => {
    renderPath('/fancy-cat-ops')

    expect(screen.getByLabelText(/hemlighet|secret/i)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /mitt förslag/i })).not.toBeInTheDocument()
  })
})
