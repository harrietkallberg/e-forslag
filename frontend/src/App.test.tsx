import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { AppRoutes } from './App'

vi.mock('./lib/api', () => ({
  anslutnaKommuner: vi.fn().mockResolvedValue([]),
  searchProposals: vi.fn().mockResolvedValue([]),
}))

function renderPath(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AppRoutes />
    </MemoryRouter>,
  )
}

describe('routes', () => {
  it.each(['/', '/startsida', '/utforska', '/forslag/falun-2080'])('%s is the search', (path) => {
    renderPath(path)
    expect(screen.getByRole('searchbox')).toBeInTheDocument()
  })

  it('mounts /fancy-cat-ops without the search', () => {
    renderPath('/fancy-cat-ops')
    expect(screen.getByLabelText(/hemlighet|secret/i)).toBeInTheDocument()
    expect(screen.queryByRole('searchbox')).not.toBeInTheDocument()
  })
})
