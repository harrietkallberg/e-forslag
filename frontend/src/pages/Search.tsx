import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { anslutnaKommuner, searchProposals } from '../lib/api'
import { statusChip } from '../lib/status'
import type { Kommun, Proposal } from '../types'
import './Search.css'

const MIN_QUERY_LENGTH = 2
const MAX_RESULTS = 50 // the API's cap
const DEBOUNCE_MS = 300

/** `proposals: null` is a failed search. */
type Answer = { search: string; proposals: Proposal[] | null }

type Form = { text: string; kommun: string; oppna: boolean }

/** The form as URL and API parameters; what is not set is left out. */
function toParams({ text, kommun, oppna }: Form): URLSearchParams {
  const params = new URLSearchParams()
  if (text) params.set('q', text)
  if (kommun) params.set('kommun', kommun)
  if (oppna) params.set('oppna', '1')
  return params
}

/** What to ask the API for, or '' when there is neither text nor a filter. */
function toSearch(form: Form): string {
  const q = form.text.trim()
  return toParams({ ...form, text: q.length >= MIN_QUERY_LENGTH ? q : '' }).toString()
}

export default function Search() {
  const [params, setParams] = useSearchParams()
  // The form lives here, not in the URL: router updates are transitions, and an
  // input controlled by one drops letters when the visitor types fast.
  const [form, setForm] = useState<Form>(() => ({
    text: params.get('q') ?? '',
    kommun: params.get('kommun') ?? '',
    oppna: params.get('oppna') === '1',
  }))
  const [answer, setAnswer] = useState<Answer | null>(null)
  const search = toSearch(form)
  // An answer to an older search is never shown for a newer one.
  const current = search && answer?.search === search ? answer : null

  function change(part: Partial<Form>) {
    const next = { ...form, ...part }
    setForm(next)
    setParams(toParams(next), { replace: true })
  }

  useEffect(() => {
    if (!search) return
    const abort = new AbortController()
    const timer = setTimeout(() => {
      searchProposals(search, abort.signal)
        .then((proposals) => {
          if (!abort.signal.aborted) setAnswer({ search, proposals })
        })
        .catch(() => {
          if (!abort.signal.aborted) setAnswer({ search, proposals: null })
        })
    }, DEBOUNCE_MS)
    return () => {
      clearTimeout(timer)
      abort.abort()
    }
  }, [search])

  return (
    <main className="search">
      <h1>Mitt Förslag</h1>
      <input
        type="search"
        value={form.text}
        onChange={(e) => change({ text: e.target.value })}
        placeholder="Sök medborgarförslag"
        aria-label="Sök medborgarförslag"
        autoFocus
      />
      <div className="search-filters">
        <KommunFilter value={form.kommun} onChange={(kommun) => change({ kommun })} />
        <label>
          <input
            type="checkbox"
            checked={form.oppna}
            onChange={(e) => change({ oppna: e.target.checked })}
          />
          Bara öppna för röstning
        </label>
      </div>
      <p role="status">{statusLine(search, current)}</p>
      <ul>
        {current?.proposals?.map((proposal) => <Result key={proposal.id} proposal={proposal} />)}
      </ul>
    </main>
  )
}

/** Without the list of Kommuner the search still works, so a failure is silent. */
function KommunFilter({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const [kommuner, setKommuner] = useState<Kommun[]>([])

  useEffect(() => {
    const abort = new AbortController()
    anslutnaKommuner(abort.signal)
      .then((found) => {
        if (abort.signal.aborted) return
        setKommuner([...found].sort((a, b) => a.proper_name.localeCompare(b.proper_name, 'sv')))
      })
      .catch(() => {})
    return () => abort.abort()
  }, [])

  const listed = !value || kommuner.some((kommun) => kommun.safe_name === value)
  return (
    <select aria-label="Kommun" value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">Alla kommuner</option>
      {listed ? null : <option value={value}>{value}</option>}
      {kommuner.map((kommun) => (
        <option key={kommun.safe_name} value={kommun.safe_name}>
          {kommun.proper_name}
        </option>
      ))}
    </select>
  )
}

function statusLine(search: string, current: Answer | null): string {
  if (!search) return ''
  if (!current) return 'Söker…'
  if (!current.proposals) return 'Sökningen misslyckades. Försök igen.'
  const count = current.proposals.length
  if (count === 0) return 'Inga förslag hittades.'
  if (count >= MAX_RESULTS) return `Visar de ${MAX_RESULTS} första träffarna.`
  return count === 1 ? '1 träff' : `${count} träffar`
}

function Result({ proposal }: { proposal: Proposal }) {
  const chip = statusChip(proposal)
  return (
    <li>
      <div className="search-text">
        <h2>{proposal.title}</h2>
        <p>
          <span>{proposal.municipality_name}</span>
          {chip ? (
            <span className="search-status">
              <span aria-hidden className="search-dot" style={{ background: chip.tone }} />
              {chip.label}
            </span>
          ) : null}
        </p>
      </div>
      {proposal.voting_active && proposal.rostlank ? (
        <a
          className="search-vote"
          href={proposal.rostlank}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={`Rösta på ${proposal.title} (öppnas i ny flik)`}
        >
          Rösta
        </a>
      ) : null}
    </li>
  )
}
