import { fireEvent, render, screen, within } from '@testing-library/react'
import { BrowserRouter, MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { anslutnaKommuner, searchProposals } from '../lib/api'
import type { Proposal } from '../types'
import Search from './Search'

vi.mock('../lib/api', () => ({ anslutnaKommuner: vi.fn(), searchProposals: vi.fn() }))
const search = vi.mocked(searchProposals)

function forslag(over: Partial<Proposal> = {}): Proposal {
  return {
    id: '1',
    title: 'Fler cykelbanor',
    municipality_name: 'Falun',
    standardized_decision: 'Röstning pågår',
    utfall: null,
    voting_active: true,
    rostlank: 'https://example.se/rosta/1',
    ...over,
  }
}

function open(path = '/') {
  render(
    <MemoryRouter initialEntries={[path]}>
      <Search />
    </MemoryRouter>,
  )
  return screen.getByRole('searchbox')
}

function type(input: HTMLElement, value: string) {
  fireEvent.change(input, { target: { value } })
}

beforeEach(() => {
  search.mockReset()
  search.mockResolvedValue([])
  vi.mocked(anslutnaKommuner).mockResolvedValue([
    { safe_name: 'ostersund-2380', proper_name: 'Östersund' },
    { safe_name: 'falun-2080', proper_name: 'Falun' },
  ])
})
afterEach(() => {
  vi.useRealTimers()
})

describe('Search', () => {
  it('starts as an empty search bar', () => {
    open()
    expect(search).not.toHaveBeenCalled()
    expect(screen.queryByRole('listitem')).not.toBeInTheDocument()
  })

  it('shows Kommun, Status and a vote button on a Förslag open for voting', async () => {
    search.mockResolvedValue([forslag()])
    type(open(), 'cykel')

    expect(await screen.findByText('Fler cykelbanor')).toBeInTheDocument()
    expect(within(screen.getByRole('listitem')).getByText('Falun')).toBeInTheDocument()
    expect(screen.getByText('Röstning pågår')).toBeInTheDocument()
    const vote = screen.getByRole('link', { name: /rösta/i })
    expect(vote).toHaveAttribute('href', 'https://example.se/rosta/1')
    expect(vote).toHaveAttribute('rel', 'noopener noreferrer')
  })

  it('shows the Utfall and no vote button when voting is closed, even with a link', async () => {
    search.mockResolvedValue([
      forslag({ voting_active: false, standardized_decision: 'Beslut fattat', utfall: 'Genomförs' }),
    ])
    open('/?q=cykel')

    expect(await screen.findByText('Genomförs')).toBeInTheDocument()
    expect(screen.queryByText('Beslut fattat')).not.toBeInTheDocument()
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
  })

  it('shows no vote button when there is no Röstlänk', async () => {
    search.mockResolvedValue([forslag({ rostlank: null })])
    open('/?q=cykel')
    await screen.findByText('Fler cykelbanor')
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
  })

  it('says so when nothing matches, and when the search fails', async () => {
    const input = open('/?q=xyzzy')
    expect(await screen.findByText('Inga förslag hittades.')).toBeInTheDocument()

    search.mockRejectedValue(new Error('nere'))
    type(input, 'cykel')
    expect(await screen.findByText(/misslyckades/)).toBeInTheDocument()
  })

  it('searches once the visitor stops typing, and not for a single letter', () => {
    vi.useFakeTimers()
    const input = open()
    type(input, 'c')
    vi.advanceTimersByTime(1000)
    expect(search).not.toHaveBeenCalled()

    type(input, 'cyk')
    vi.advanceTimersByTime(100)
    type(input, 'cykel')
    vi.advanceTimersByTime(1000)
    expect(search).toHaveBeenCalledTimes(1)
    expect(search.mock.calls[0][0]).toBe('q=cykel')
  })

  it('filters on Kommun and open voting, beside the text', async () => {
    const input = open()
    type(input, 'cykel')
    await screen.findByRole('option', { name: 'Falun' })
    fireEvent.change(screen.getByLabelText('Kommun'), { target: { value: 'falun-2080' } })
    fireEvent.click(screen.getByLabelText('Bara öppna för röstning'))

    await vi.waitFor(() =>
      expect(search.mock.lastCall?.[0]).toBe('q=cykel&kommun=falun-2080&oppna=1'),
    )
  })

  it('lists a Kommun without any text, and nothing once the filter is cleared', async () => {
    search.mockResolvedValue([forslag()])
    open('/?kommun=falun-2080')
    expect(await screen.findByText('Fler cykelbanor')).toBeInTheDocument()
    expect(search.mock.lastCall?.[0]).toBe('kommun=falun-2080')

    fireEvent.change(screen.getByLabelText('Kommun'), { target: { value: '' } })
    expect(screen.queryByText('Fler cykelbanor')).not.toBeInTheDocument()
  })

  it('lists Kommuner in Swedish order', async () => {
    open()
    await screen.findByRole('option', { name: 'Falun' })
    expect(screen.getAllByRole('option').map((o) => o.textContent)).toEqual([
      'Alla kommuner',
      'Falun',
      'Östersund',
    ])
  })

  it('still searches when the Kommun list fails', async () => {
    vi.mocked(anslutnaKommuner).mockRejectedValue(new Error('nere'))
    search.mockResolvedValue([forslag()])
    open('/?q=cykel&kommun=falun-2080')
    expect(await screen.findByText('Fler cykelbanor')).toBeInTheDocument()
    expect(screen.getByLabelText('Kommun')).toHaveValue('falun-2080')
  })

  it('keeps every letter when the visitor types faster than the router updates', () => {
    render(
      <BrowserRouter>
        <Search />
      </BrowserRouter>,
    )
    const input = screen.getByRole<HTMLInputElement>('searchbox')
    const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
    // Native events outside act(): each letter is appended to whatever the
    // input shows at that moment, as a browser does.
    for (const letter of 'belysning') {
      setValue.call(input, input.value + letter)
      input.dispatchEvent(new Event('input', { bubbles: true }))
    }
    expect(input.value).toBe('belysning')
    window.history.replaceState(null, '', '/')
  })

  it('never shows an older answer for a newer query', async () => {
    let answerOld: (p: Proposal[]) => void = () => {}
    search.mockImplementationOnce(() => new Promise((resolve) => (answerOld = resolve)))
    const input = open('/?q=gammal')
    await vi.waitFor(() => expect(search).toHaveBeenCalledTimes(1))

    search.mockResolvedValue([forslag({ title: 'Ny träff' })])
    type(input, 'ny')
    answerOld([forslag({ title: 'Gammal träff' })])

    expect(await screen.findByText('Ny träff')).toBeInTheDocument()
    expect(screen.queryByText('Gammal träff')).not.toBeInTheDocument()
  })
})
