import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useMunicipality } from '../contexts/MunicipalityContext'
import { useMunicipalityMap } from '../hooks/useMunicipalityMap'
import { useProposals } from '../hooks/useProposals'
import { ProposalCard } from '../components/ProposalCard'
import { OmforeslaDialog } from '../components/OmforeslaDialog'
import { useTheme } from '../hooks/useTheme.tsx'
import { backgrounds, getColors, radii, spacing, typography } from '../theme'
import { TOP_NAV_HEIGHT } from '../components/TopNav'
import type { Proposal } from '../types'
import { statusLabel } from '../lib/status'

export default function Explore() {
  // Pass undefined to fetch all proposals across all municipalities
  const { proposals, loading, error } = useProposals(undefined)
  const { mapData, loading: mapLoading } = useMunicipalityMap()
  const { hemkommun, hemkommunName } = useMunicipality()
  const [searchParams] = useSearchParams()
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState<Proposal | null>(null)
  const [omforeslaProposal, setOmforeslaProposal] = useState<Proposal | null>(null)
  const [needsHemkommun, setNeedsHemkommun] = useState(false)
  const [missingLamnalank, setMissingLamnalank] = useState(false)
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)

  const hemkommunRow = mapData.find((m) => m.safe_name === hemkommun)
  const lamnalank = hemkommunRow?.lamnalank ?? null
  const deepLinkId = searchParams.get('forslag')

  useEffect(() => {
    if (!deepLinkId || proposals.length === 0) return
    const match = proposals.find((p) => p.id === deepLinkId)
    if (match) setSelected(match)
  }, [deepLinkId, proposals])

  const getMunicipalityName = (code: string) => {
    return code ? code.charAt(0).toUpperCase() + code.slice(1).toLowerCase() : code
  }

  const needle = query.trim().toLowerCase()
  const visible = needle
    ? proposals.filter((p) => {
        const haystack = [p.title, p.summary, p.description, p.municipality_safe_name]
          .filter(Boolean)
          .join(' ')
          .toLowerCase()
        return haystack.includes(needle)
      })
    : proposals

  function requestOmforesla(proposal: Proposal) {
    if (!hemkommun) {
      setNeedsHemkommun(true)
      return
    }
    if (!lamnalank) {
      setMissingLamnalank(true)
      return
    }
    setOmforeslaProposal(proposal)
  }

  return (
    <>
      <div
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background: backgrounds.pageSoftVertical(themeMode),
          zIndex: 0,
          pointerEvents: 'none',
        }}
      />
      <div
        style={{
          position: 'relative',
          zIndex: 1,
          minHeight: '100vh',
          padding: spacing.xl,
          paddingTop: TOP_NAV_HEIGHT + spacing.xl,
          color: colors.textDefault,
          fontFamily: typography.fontFamily,
        }}
      >
        <label
          style={{
            display: 'block',
            marginBottom: spacing.lg,
            maxWidth: 480,
          }}
        >
          <span
            style={{
              display: 'block',
              marginBottom: spacing.sm,
              color: colors.textMuted,
              fontSize: 14,
            }}
          >
            Sök förslag
          </span>
          <input
            type="search"
            role="searchbox"
            aria-label="Sök förslag"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Titel, text eller kommun…"
            style={{
              width: '100%',
              boxSizing: 'border-box',
              padding: `${spacing.sm}px ${spacing.md}px`,
              borderRadius: radii.m,
              border: `1px solid ${colors.borderSubtle}`,
              background: colors.surfaceElevated,
              color: colors.textDefault,
              fontFamily: typography.fontFamily,
              fontSize: 16,
            }}
          />
        </label>

        {loading && <p>Laddar alla förslag...</p>}
        {error && (
          <p style={{ color: colors.textMuted ?? '#666', marginBottom: spacing.lg }}>
            Kunde inte hämta förslag: {error}
          </p>
        )}

        {selected ? (
          <section
            role="region"
            aria-label="Förslagsdetalj"
            style={{
              marginBottom: spacing.xl,
              maxWidth: 720,
              padding: spacing.xl,
              borderRadius: radii.xl,
              border: `1px solid ${colors.borderSubtle}`,
              background: colors.surfaceElevated,
            }}
          >
            <p style={{ margin: `0 0 ${spacing.sm}px`, color: colors.textMuted, fontSize: 14 }}>
              {getMunicipalityName(selected.municipality_safe_name)} · {statusLabel(selected)}
            </p>
            <h2 style={{ margin: `0 0 ${spacing.md}px`, fontSize: 22 }}>{selected.title}</h2>
            {selected.summary ? (
              <p style={{ margin: `0 0 ${spacing.md}px`, lineHeight: 1.6 }}>{selected.summary}</p>
            ) : null}
            {selected.description ? (
              <p style={{ margin: 0, lineHeight: 1.6, color: colors.textSubtle }}>
                {selected.description}
              </p>
            ) : null}
            <div style={{ display: 'flex', gap: spacing.md, marginTop: spacing.lg, flexWrap: 'wrap' }}>
              <button
                type="button"
                onClick={() => setSelected(null)}
                style={{
                  padding: `${spacing.sm}px ${spacing.lg}px`,
                  borderRadius: radii.m,
                  border: `1px solid ${colors.borderSubtle}`,
                  background: 'transparent',
                  color: colors.textDefault,
                  cursor: 'pointer',
                }}
              >
                Tillbaka till listan
              </button>
              {!mapLoading ? (
                <button
                  type="button"
                  onClick={() => requestOmforesla(selected)}
                  style={{
                    padding: `${spacing.sm}px ${spacing.lg}px`,
                    borderRadius: radii.m,
                    border: `1px solid ${colors.borderSubtle}`,
                    background: colors.surfaceElevated,
                    color: colors.textDefault,
                    cursor: 'pointer',
                    fontWeight: 600,
                  }}
                >
                  Omföreslå
                </button>
              ) : null}
            </div>
          </section>
        ) : null}

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))',
            gap: spacing.xl,
          }}
        >
          {visible.map((proposal) => (
            <div key={proposal.id} style={{ position: 'relative' }}>
              <div
                onClick={() => setSelected(proposal)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    setSelected(proposal)
                  }
                }}
                style={{ cursor: 'pointer' }}
              >
                <div>{getMunicipalityName(proposal.municipality_safe_name)}</div>
                <ProposalCard proposal={proposal} compact />
              </div>
              {!mapLoading ? (
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation()
                    requestOmforesla(proposal)
                  }}
                  style={{
                    marginTop: spacing.md,
                    padding: `${spacing.sm}px ${spacing.lg}px`,
                    borderRadius: radii.m,
                    border: `1px solid ${colors.borderSubtle}`,
                    background: colors.surfaceElevated,
                    color: colors.textDefault,
                    cursor: 'pointer',
                    fontWeight: 600,
                  }}
                >
                  Omföreslå
                </button>
              ) : null}
            </div>
          ))}
        </div>
      </div>

      {omforeslaProposal && lamnalank ? (
        <OmforeslaDialog
          proposal={omforeslaProposal}
          hemkommunName={hemkommunName || hemkommunRow?.proper_name || 'Hemkommun'}
          lamnalank={lamnalank}
          onClose={() => setOmforeslaProposal(null)}
        />
      ) : null}

      {needsHemkommun ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="needs-hemkommun-title"
          style={{
            position: 'fixed',
            inset: 0,
            zIndex: 2000,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            background: 'rgba(0,0,0,0.4)',
            padding: spacing.xl,
          }}
        >
          <div
            style={{
              background: colors.surfaceElevated,
              color: colors.textDefault,
              borderRadius: radii.xl,
              padding: spacing.xxl,
              maxWidth: 440,
              width: '100%',
              fontFamily: typography.fontFamily,
              boxShadow: '0 16px 40px rgba(0,0,0,0.2)',
            }}
          >
            <h2 id="needs-hemkommun-title" style={{ margin: `0 0 ${spacing.md}px`, fontSize: 20 }}>
              Välj Hemkommun först
            </h2>
            <p style={{ margin: `0 0 ${spacing.lg}px`, lineHeight: 1.5, color: colors.textMuted }}>
              Sätt Hemkommun via Startsida eller växlaren innan du kan Omföreslå.
            </p>
            <div style={{ display: 'flex', gap: spacing.md, justifyContent: 'flex-end' }}>
              <button
                type="button"
                onClick={() => setNeedsHemkommun(false)}
                style={{
                  padding: `${spacing.sm}px ${spacing.lg}px`,
                  borderRadius: radii.m,
                  border: `1px solid ${colors.borderSubtle}`,
                  background: 'transparent',
                  color: colors.textDefault,
                  cursor: 'pointer',
                }}
              >
                Stäng
              </button>
              <Link
                to="/"
                onClick={() => setNeedsHemkommun(false)}
                style={{
                  padding: `${spacing.sm}px ${spacing.lg}px`,
                  borderRadius: radii.m,
                  border: 'none',
                  background: colors.primary,
                  color: colors.textOnPrimary,
                  textDecoration: 'none',
                  fontWeight: 600,
                }}
              >
                Till Startsida
              </Link>
            </div>
          </div>
        </div>
      ) : null}

      {missingLamnalank ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="missing-lamnalank-title"
          style={{
            position: 'fixed',
            inset: 0,
            zIndex: 2000,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            background: 'rgba(0,0,0,0.4)',
            padding: spacing.xl,
          }}
        >
          <div
            style={{
              background: colors.surfaceElevated,
              color: colors.textDefault,
              borderRadius: radii.xl,
              padding: spacing.xxl,
              maxWidth: 440,
              width: '100%',
              fontFamily: typography.fontFamily,
              boxShadow: '0 16px 40px rgba(0,0,0,0.2)',
            }}
          >
            <h2 id="missing-lamnalank-title" style={{ margin: `0 0 ${spacing.md}px`, fontSize: 20 }}>
              Ingen Lämnalänk
            </h2>
            <p style={{ margin: `0 0 ${spacing.lg}px`, lineHeight: 1.5, color: colors.textMuted }}>
              Din Hemkommun saknar Lämnalänk just nu, så Omföreslå går inte. Byt Hemkommun via
              växlaren om du vill lämna förslaget någon annanstans.
            </p>
            <div style={{ display: 'flex', gap: spacing.md, justifyContent: 'flex-end' }}>
              <button
                type="button"
                onClick={() => setMissingLamnalank(false)}
                style={{
                  padding: `${spacing.sm}px ${spacing.lg}px`,
                  borderRadius: radii.m,
                  border: `1px solid ${colors.borderSubtle}`,
                  background: 'transparent',
                  color: colors.textDefault,
                  cursor: 'pointer',
                }}
              >
                Stäng
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </>
  )
}
