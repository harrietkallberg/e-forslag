import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import { ProposalCard } from './ProposalCard'

const proposal = {
  id: 'p1',
  municipality_safe_name: 'falun',
  matter_id: 'm1',
  title: 'Fler cykelbanor längs Åsgatan',
  votes: 12,
  voting_active: true,
}

describe('compact ProposalCard', () => {
  it('shows Status dot, Status label and votes — not Ämne', () => {
    render(
      <ThemeProvider>
        <ProposalCard proposal={proposal} compact />
      </ThemeProvider>,
    )

    expect(screen.getByText('Röstning pågår')).toBeInTheDocument()
    expect(screen.getByText(/12 röster/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/status: röstning pågår/i)).toBeInTheDocument()
    expect(screen.queryByText(/kategori|ämne|trafik|skola/i)).not.toBeInTheDocument()
  })
})
