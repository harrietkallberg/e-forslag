import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../hooks/useTheme.tsx'
import { Forslagsdetalj } from './Forslagsdetalj'

const proposal = {
  id: 'p1',
  municipality_safe_name: 'falun',
  matter_id: 'm1',
  title: 'Fler cykelbanor',
  summary: 'Kort sammanfattning',
  description: 'Bygg cykelbanor längs Strandvägen.',
  votes: 12,
  voting_active: true,
  progress_num: 2,
}

function renderDetail(props: Partial<React.ComponentProps<typeof Forslagsdetalj>> = {}) {
  return render(
    <ThemeProvider>
      <Forslagsdetalj
        proposal={proposal}
        onClose={vi.fn()}
        actions={<button type="button">Rösta</button>}
        {...props}
      />
    </ThemeProvider>,
  )
}

describe('Förslagsdetalj shell', () => {
  it('shows title, summary, description, Status and votes', () => {
    renderDetail()

    const detail = screen.getByRole('region', { name: /förslagsdetalj/i })
    expect(within(detail).getByRole('heading', { name: /fler cykelbanor/i })).toBeInTheDocument()
    expect(within(detail).getByText(/kort sammanfattning/i)).toBeInTheDocument()
    expect(within(detail).getByText(/bygg cykelbanor/i)).toBeInTheDocument()
    expect(within(detail).getByText(/röstning pågår/i)).toBeInTheDocument()
    expect(within(detail).getByText(/12 röster/i)).toBeInTheDocument()
  })

  it('shows Ämne when present', () => {
    renderDetail({ proposal: { ...proposal, amne: 'Trafik' } })

    expect(screen.getByText('Trafik')).toBeInTheDocument()
  })

  it('omits Ämne when null or absent', () => {
    renderDetail()
    expect(screen.queryByText(/trafik|skola/i)).not.toBeInTheDocument()

    renderDetail({ proposal: { ...proposal, amne: null } })
    expect(screen.queryByText(/trafik|skola/i)).not.toBeInTheDocument()
  })

  it('shows progress bar only in detail when requested', () => {
    const { rerender } = render(
      <ThemeProvider>
        <Forslagsdetalj
          proposal={proposal}
          onClose={vi.fn()}
          actions={null}
          showProgress
        />
      </ThemeProvider>,
    )

    expect(screen.getByRole('progressbar')).toBeInTheDocument()

    rerender(
      <ThemeProvider>
        <Forslagsdetalj proposal={proposal} onClose={vi.fn()} actions={null} />
      </ThemeProvider>,
    )
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument()
  })

  it('shows image thumbnails for image attachments', () => {
    renderDetail({
      proposal: {
        ...proposal,
        files: [{ name: 'skiss.png', url: 'https://example.com/skiss.png' }],
      },
    })

    const img = screen.getByRole('img', { name: /skiss\.png/i })
    expect(img).toHaveAttribute('src', 'https://example.com/skiss.png')
  })

  it('shows a file-icon link for non-image attachments', () => {
    renderDetail({
      proposal: {
        ...proposal,
        files: [{ name: 'rapport.pdf', url: 'https://example.com/rapport.pdf' }],
      },
    })

    const link = screen.getByRole('link', { name: /rapport\.pdf/i })
    expect(link).toHaveAttribute('href', 'https://example.com/rapport.pdf')
    expect(screen.queryByRole('img', { name: /rapport\.pdf/i })).not.toBeInTheDocument()
  })

  it('omits the Bifogade filer section when there are no attachments', () => {
    renderDetail()
    expect(screen.queryByText(/bifogade filer/i)).not.toBeInTheDocument()
  })

  it('renders context actions without inventing a detail route', () => {
    const onClose = vi.fn()
    renderDetail({
      onClose,
      actions: <button type="button">Omföreslå</button>,
    })

    expect(screen.getByRole('button', { name: /omföreslå/i })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /stäng detalj/i }))
    expect(onClose).toHaveBeenCalled()
  })
})
