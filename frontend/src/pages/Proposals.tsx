import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useProposals } from '../hooks/useProposals'
import { useMunicipalityMap } from '../hooks/useMunicipalityMap'
import { ProposalCard } from '../components/ProposalCard'
import { Forslagsdetalj } from '../components/Forslagsdetalj'
import { OmforeslaDialog } from '../components/OmforeslaDialog'
import { TOP_NAV_HEIGHT } from '../components/TopNav'
import { brand } from '../theme'
import type { Proposal } from '../types'
import {
  canonicalMunicipalitySafeName,
  municipalitySafeNamesMatch,
} from '../lib/municipalitySafeName'

type SortMode = 'mest-rostade' | 'nyast' | 'snart-stangande'

const SORT_LABELS: Record<SortMode, string> = {
  'mest-rostade': 'Mest röstade',
  nyast: 'Nyast',
  'snart-stangande': 'Snart stängande',
}

const SORT_OPTIONS: SortMode[] = ['mest-rostade', 'nyast', 'snart-stangande']

function endDateTime(proposal: Proposal): number {
  return proposal.end_date ? Date.parse(proposal.end_date) : Number.POSITIVE_INFINITY
}

function sortProposals(proposals: Proposal[], mode: SortMode): Proposal[] {
  const sorted = [...proposals]
  if (mode === 'nyast') {
    return sorted.sort((a, b) => endDateTime(b) - endDateTime(a))
  }
  if (mode === 'snart-stangande') {
    return sorted.sort((a, b) => endDateTime(a) - endDateTime(b))
  }
  return sorted.sort((a, b) => b.votes - a.votes)
}

function initialOf(name: string) {
  return (name.trim().charAt(0) || '?').toUpperCase()
}

export default function Proposals() {
  const { municipality_safe_name } = useParams()
  const canonicalSafeName = canonicalMunicipalitySafeName(municipality_safe_name)
  const { mapData, inSystemData, loading: mapLoading, error: mapError } = useMunicipalityMap()
  const [includeAvslutade, setIncludeAvslutade] = useState(false)
  const [omforeslaProposal, setOmforeslaProposal] = useState<Proposal | null>(null)
  const [selected, setSelected] = useState<Proposal | null>(null)
  const [sortMode, setSortMode] = useState<SortMode>('mest-rostade')
  const [sortMenuOpen, setSortMenuOpen] = useState(false)
  const { active, loading, error } = useProposals(
    canonicalSafeName || municipality_safe_name,
    undefined,
    includeAvslutade,
  )

  const pageMunicipality =
    mapData.find((m) => municipalitySafeNamesMatch(m.safe_name, municipality_safe_name)) ||
    inSystemData.find((m) => municipalitySafeNamesMatch(m.safe_name, municipality_safe_name))

  // Page municipality wins — Hemkommun is a visitor preference, not this Kommunsida's title.
  const displayName = pageMunicipality?.proper_name || municipality_safe_name || ''

  const lamnalank = pageMunicipality?.lamnalank ?? null
  const isAnsluten = pageMunicipality?.in_system === true

  const err = error || mapError
  if (mapLoading) return <p style={{ color: brand.text, fontFamily: brand.font, padding: 24 }}>Laddar...</p>
  if (mapError) {
    return (
      <p style={{ color: '#c00', fontFamily: brand.font, padding: 24 }}>
        Kunde inte hämta kommun: {mapError}
      </p>
    )
  }

  if (pageMunicipality && !isAnsluten) {
    return (
      <div
        style={{
          minHeight: '100vh',
          background: brand.page,
          color: brand.text,
          fontFamily: brand.font,
          padding: `calc(${TOP_NAV_HEIGHT}px + 24px) 24px 48px`,
          maxWidth: 920,
        }}
      >
        <h1 style={{ margin: 0 }}>{displayName}</h1>
        <p style={{ color: brand.textMuted, lineHeight: 1.5 }}>
          Den här kommunen är ännu inte ansluten till Mitt Förslag. Vi speglar
          inga förslag här. Kontakta kommunen för att lämna eller rösta på
          medborgarförslag.
        </p>
      </div>
    )
  }

  if (loading) return <p style={{ color: brand.text, fontFamily: brand.font, padding: 24 }}>Laddar...</p>
  if (err) {
    return (
      <p style={{ color: '#c00', fontFamily: brand.font, padding: 24 }}>
        Kunde inte hämta förslag: {err}
      </p>
    )
  }

  const sorted = sortProposals(active, sortMode)
  const activeCount = active.filter((p) => p.voting_active).length

  return (
    <>
      <div
        style={{
          minHeight: '100vh',
          background: brand.page,
          color: brand.text,
          fontFamily: brand.font,
          paddingTop: TOP_NAV_HEIGHT,
        }}
      >
        <div style={{ maxWidth: 1180, margin: '0 auto', padding: '28px 24px 64px' }}>
          <nav aria-label="Brödsmula" style={{ marginBottom: 16, fontSize: 14, color: brand.textMuted }}>
            <Link to="/startsida" style={{ color: brand.textMuted, textDecoration: 'none' }}>
              Startsida
            </Link>
            {' / '}
            <span style={{ color: brand.plumDark, fontWeight: 600 }}>{displayName}</span>
          </nav>
          <div
            style={{
              display: 'flex',
              alignItems: 'flex-start',
              gap: 16,
              flexWrap: 'wrap',
              marginBottom: 28,
            }}
          >
            <div
              aria-hidden
              style={{
                width: 56,
                height: 56,
                borderRadius: '50%',
                background: brand.plum,
                color: brand.cream,
                display: 'grid',
                placeItems: 'center',
                fontWeight: 700,
                fontSize: 22,
                flexShrink: 0,
              }}
            >
              {initialOf(displayName)}
            </div>
            <div style={{ flex: '1 1 220px', minWidth: 0 }}>
              <h1 style={{ margin: '0 0 6px', fontSize: 28, letterSpacing: '-0.02em' }}>
                {displayName}sförslag
              </h1>
              <p style={{ margin: 0, color: brand.textMuted, fontSize: 14 }}>
                {activeCount} aktiva förslag
              </p>
            </div>
            {lamnalank ? (
              <a
                href={lamnalank}
                target="_blank"
                rel="noopener noreferrer"
                style={{
                  alignSelf: 'center',
                  color: brand.cream,
                  background: brand.plum,
                  textDecoration: 'none',
                  fontWeight: 600,
                  padding: '12px 18px',
                  borderRadius: 999,
                  fontSize: 14,
                }}
              >
                Lämna ett förslag hos kommunen →
              </a>
            ) : null}
          </div>

          <div
            style={{
              display: 'flex',
              gap: 10,
              flexWrap: 'wrap',
              alignItems: 'flex-start',
              marginBottom: 20,
              position: 'relative',
            }}
          >
            <label
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 8,
                color: brand.text,
                cursor: 'pointer',
                background: brand.surface,
                border: `1px solid ${brand.border}`,
                borderRadius: 999,
                padding: '10px 16px',
                fontSize: 14,
                fontWeight: 600,
              }}
            >
              <input
                type="checkbox"
                checked={includeAvslutade}
                onChange={(e) => setIncludeAvslutade(e.target.checked)}
              />
              Visa avslutade
            </label>

            <div style={{ position: 'relative' }}>
              <button
                type="button"
                onClick={() => setSortMenuOpen((open) => !open)}
                style={{
                  background: brand.surface,
                  border: `1px solid ${brand.border}`,
                  borderRadius: 999,
                  padding: '10px 16px',
                  fontSize: 14,
                  fontWeight: 600,
                  color: brand.text,
                  cursor: 'pointer',
                  fontFamily: brand.font,
                }}
              >
                ⇅ Sortera: {SORT_LABELS[sortMode]} ▾
              </button>
              {sortMenuOpen ? (
                <div
                  style={{
                    position: 'absolute',
                    top: 'calc(100% + 8px)',
                    left: 0,
                    zIndex: 5,
                    minWidth: 220,
                    background: brand.surface,
                    border: `1px solid ${brand.border}`,
                    borderRadius: 14,
                    padding: 8,
                    boxShadow: '0 12px 28px hsl(0 0% 0% / 0.1)',
                  }}
                >
                  {SORT_OPTIONS.map((option) => {
                    const activeOption = option === sortMode
                    return (
                      <button
                        key={option}
                        type="button"
                        onClick={() => {
                          setSortMode(option)
                          setSortMenuOpen(false)
                        }}
                        style={{
                          display: 'block',
                          width: '100%',
                          textAlign: 'left',
                          background: 'transparent',
                          border: 'none',
                          borderRadius: 10,
                          padding: '10px 12px',
                          fontSize: 14,
                          fontFamily: brand.font,
                          cursor: 'pointer',
                          fontWeight: activeOption ? 700 : 500,
                          color: activeOption ? brand.plum : brand.text,
                        }}
                      >
                        {SORT_LABELS[option]}
                      </button>
                    )
                  })}
                </div>
              ) : null}
            </div>
          </div>

          <div
            style={{
              display: 'flex',
              gap: 24,
              alignItems: 'flex-start',
              flexWrap: selected ? 'nowrap' : 'wrap',
            }}
          >
            <div
              style={{
                flex: selected ? '0 0 440px' : '1 1 100%',
                maxWidth: selected ? 440 : 920,
                width: selected ? 440 : '100%',
                transition: 'width .3s ease, max-width .3s ease, flex-basis .3s ease',
                minWidth: 0,
              }}
            >
              {sorted.length === 0 ? (
                <p style={{ color: brand.textMuted }}>
                  {includeAvslutade ? 'Inga förslag just nu.' : 'Inga aktiva förslag just nu.'}
                </p>
              ) : (
                <ul
                  style={{
                    listStyle: 'none',
                    margin: 0,
                    padding: 0,
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 16,
                  }}
                >
                  {sorted.map((proposal) => {
                    const isSelected = selected?.id === proposal.id
                    return (
                      <li key={proposal.id}>
                        <div
                          onClick={() => setSelected(proposal)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter' || e.key === ' ') {
                              e.preventDefault()
                              setSelected(proposal)
                            }
                          }}
                          style={{
                            cursor: 'pointer',
                            borderRadius: 14,
                            outline: isSelected
                              ? `2px solid ${brand.plumDark}`
                              : `1px solid ${brand.border}`,
                            outlineOffset: 0,
                          }}
                        >
                          <ProposalCard proposal={proposal} compact />
                        </div>
                        {proposal.voting_active ? (
                          <button
                            type="button"
                            disabled={!proposal.rostlank}
                            onClick={() => {
                              if (!proposal.rostlank) return
                              window.open(proposal.rostlank, '_blank', 'noopener,noreferrer')
                            }}
                            style={{
                              marginTop: 10,
                              padding: '8px 16px',
                              borderRadius: 10,
                              border: `1px solid ${brand.border}`,
                              background: proposal.rostlank ? brand.plum : brand.surface,
                              color: proposal.rostlank ? brand.cream : brand.textMuted,
                              cursor: proposal.rostlank ? 'pointer' : 'not-allowed',
                              fontWeight: 600,
                              opacity: proposal.rostlank ? 1 : 0.7,
                              fontFamily: brand.font,
                            }}
                          >
                            Rösta
                          </button>
                        ) : lamnalank ? (
                          <button
                            type="button"
                            onClick={() => setOmforeslaProposal(proposal)}
                            style={{
                              marginTop: 10,
                              padding: '8px 16px',
                              borderRadius: 10,
                              border: `1px solid ${brand.border}`,
                              background: brand.surface,
                              color: brand.text,
                              cursor: 'pointer',
                              fontWeight: 600,
                              fontFamily: brand.font,
                            }}
                          >
                            Omföreslå
                          </button>
                        ) : null}
                      </li>
                    )
                  })}
                </ul>
              )}
            </div>

            {selected ? (
              <Forslagsdetalj
                proposal={selected}
                onClose={() => setSelected(null)}
                style={{
                  flex: '1 1 360px',
                  position: 'sticky',
                  top: TOP_NAV_HEIGHT + 16,
                  alignSelf: 'flex-start',
                  maxHeight: `calc(100vh - ${TOP_NAV_HEIGHT + 32}px)`,
                  overflowY: 'auto',
                  border: `1px solid ${brand.border}`,
                  background: brand.surface,
                  boxShadow: '0 12px 28px hsl(0 0% 0% / 0.08)',
                }}
                actions={
                  <>
                    {selected.voting_active ? (
                      <button
                        type="button"
                        disabled={!selected.rostlank}
                        onClick={() => {
                          if (!selected.rostlank) return
                          window.open(selected.rostlank, '_blank', 'noopener,noreferrer')
                        }}
                        style={{
                          padding: '10px 16px',
                          borderRadius: 10,
                          border: `1px solid ${brand.border}`,
                          background: selected.rostlank ? brand.plum : brand.surface,
                          color: selected.rostlank ? brand.cream : brand.textMuted,
                          cursor: selected.rostlank ? 'pointer' : 'not-allowed',
                          fontWeight: 600,
                          fontFamily: brand.font,
                        }}
                      >
                        Rösta
                      </button>
                    ) : lamnalank ? (
                      <button
                        type="button"
                        onClick={() => setOmforeslaProposal(selected)}
                        style={{
                          padding: '10px 16px',
                          borderRadius: 10,
                          border: `1px solid ${brand.border}`,
                          background: brand.surface,
                          color: brand.text,
                          cursor: 'pointer',
                          fontWeight: 600,
                          fontFamily: brand.font,
                        }}
                      >
                        Omföreslå
                      </button>
                    ) : null}
                    <button
                      type="button"
                      onClick={() => setSelected(null)}
                      style={{
                        padding: '10px 16px',
                        borderRadius: 10,
                        border: `1px solid ${brand.border}`,
                        background: 'transparent',
                        color: brand.text,
                        cursor: 'pointer',
                        fontFamily: brand.font,
                      }}
                    >
                      Tillbaka till listan
                    </button>
                  </>
                }
              />
            ) : null}
          </div>

          <p style={{ marginTop: 36, color: brand.textMuted, maxWidth: 920 }}>
            Hittar du inget intressant?{' '}
            <Link to="/utforska" style={{ color: brand.plum, fontWeight: 700 }}>
              Utforska förslag i hela Sverige istället!
            </Link>
          </p>
        </div>
      </div>

      {omforeslaProposal && lamnalank ? (
        <OmforeslaDialog
          proposal={omforeslaProposal}
          hemkommunName={displayName || 'Hemkommun'}
          lamnalank={lamnalank}
          onClose={() => setOmforeslaProposal(null)}
        />
      ) : null}
    </>
  )
}
