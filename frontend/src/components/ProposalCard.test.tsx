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
  it('shows Status dot, Status label and votes', () => {
    render(
      <ThemeProvider>
        <ProposalCard proposal={proposal} compact />
      </ThemeProvider>,
    )

    expect(screen.getByText('Röstning pågår')).toBeInTheDocument()
    expect(screen.getByText(/12 röster/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/status: röstning pågår/i)).toBeInTheDocument()
  })

  it('shows Ämne when present', () => {
    render(
      <ThemeProvider>
        <ProposalCard proposal={{ ...proposal, amne: 'Trafik' }} compact />
      </ThemeProvider>,
    )

    expect(screen.getByText('Trafik')).toBeInTheDocument()
  })

  it('omits Ämne when null or absent', () => {
    const { rerender } = render(
      <ThemeProvider>
        <ProposalCard proposal={proposal} compact />
      </ThemeProvider>,
    )

    expect(screen.queryByText(/trafik|skola/i)).not.toBeInTheDocument()

    rerender(
      <ThemeProvider>
        <ProposalCard proposal={{ ...proposal, amne: null }} compact />
      </ThemeProvider>,
    )

    expect(screen.queryByText(/trafik|skola/i)).not.toBeInTheDocument()
  })

  it('shows Status progress bar', () => {
    render(
      <ThemeProvider>
        <ProposalCard proposal={{ ...proposal, progress_num: 3 }} compact />
      </ThemeProvider>,
    )

    expect(screen.getByRole('progressbar', { name: /statusprogress/i })).toBeInTheDocument()
  })

  it('shows Kommun when municipalityName is provided', () => {
    render(
      <ThemeProvider>
        <ProposalCard proposal={proposal} compact municipalityName="Falun" />
      </ThemeProvider>,
    )

    expect(screen.getByText('Falun')).toBeInTheDocument()
  })

  it('omits Kommun when municipalityName is absent', () => {
    render(
      <ThemeProvider>
        <ProposalCard proposal={proposal} compact />
      </ThemeProvider>,
    )

    expect(screen.queryByText('Falun')).not.toBeInTheDocument()
    expect(screen.queryByText(/falun/i)).not.toBeInTheDocument()
  })
})
