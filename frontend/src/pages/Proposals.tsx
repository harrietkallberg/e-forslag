import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { useMunicipality } from '../contexts/MunicipalityContext'
import { useProposals } from '../hooks/useProposals'
import { useMunicipalityMap } from '../hooks/useMunicipalityMap'
import { ProposalCard } from '../components/ProposalCard'
import { OmforeslaDialog } from '../components/OmforeslaDialog'
import { useTheme } from '../hooks/useTheme.tsx'
import { backgrounds, getColors, radii, spacing, typography } from '../theme'
import type { Proposal } from '../types'

export default function Proposals() {
  const { municipality_safe_name } = useParams()
  const { hemkommunName } = useMunicipality()
  const { mapData, inSystemData, loading: mapLoading, error: mapError } = useMunicipalityMap()
  const [includeAvslutade, setIncludeAvslutade] = useState(false)
  const [omforeslaProposal, setOmforeslaProposal] = useState<Proposal | null>(null)
  const { active, loading, error } = useProposals(
    municipality_safe_name,
    undefined,
    includeAvslutade,
  )
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)

  const pageMunicipality =
    mapData.find((m) => m.safe_name === municipality_safe_name) ||
    inSystemData.find((m) => m.safe_name === municipality_safe_name)

  const displayName =
    hemkommunName ||
    pageMunicipality?.proper_name ||
    municipality_safe_name ||
    ''

  const lamnalank = pageMunicipality?.lamnalank ?? null
  const isAnsluten = pageMunicipality?.in_system === true

  const err = error || mapError
  if (mapLoading) return <p style={{ color: colors.textDefault }}>Laddar...</p>
  if (mapError) {
    return <p style={{ color: colors.errorText ?? '#c00' }}>Kunde inte hämta kommun: {mapError}</p>
  }

  if (pageMunicipality && !isAnsluten) {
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
            color: colors.textDefault,
            fontFamily: typography.fontFamily,
            padding: spacing.xl,
            maxWidth: 920,
          }}
        >
          <h1 style={{ margin: 0 }}>{displayName}</h1>
          <p style={{ color: colors.textMuted, lineHeight: 1.5 }}>
            Den här kommunen är ännu inte ansluten till Mitt Förslag. Vi speglar
            inga förslag här. Kontakta kommunen för att lämna eller rösta på
            medborgarförslag.
          </p>
        </div>
      </>
    )
  }

  if (loading) return <p style={{ color: colors.textDefault }}>Laddar...</p>
  if (err) return <p style={{ color: colors.errorText ?? '#c00' }}>Kunde inte hämta förslag: {err}</p>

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
          color: colors.textDefault,
          fontFamily: typography.fontFamily,
        }}
      >
        <div
          style={{
            padding: spacing.xl,
            display: 'flex',
            flexDirection: 'column',
            gap: spacing.lg,
            maxWidth: 920,
          }}
        >
          <h1 style={{ margin: 0 }}>{displayName}sförslag</h1>

          {lamnalank ? (
            <a
              href={lamnalank}
              target="_blank"
              rel="noopener noreferrer"
              style={{
                alignSelf: 'flex-start',
                color: colors.textOnPrimary,
                background: colors.primary,
                textDecoration: 'none',
                fontWeight: 600,
                padding: `${spacing.sm}px ${spacing.lg}px`,
                borderRadius: radii.m,
              }}
            >
              Lämna ett förslag hos kommunen
            </a>
          ) : null}

          <label
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: spacing.sm,
              color: colors.textMuted,
              cursor: 'pointer',
              width: 'fit-content',
            }}
          >
            <input
              type="checkbox"
              checked={includeAvslutade}
              onChange={(e) => setIncludeAvslutade(e.target.checked)}
            />
            Visa avslutade
          </label>
        </div>

        {active.length === 0 ? (
          <p style={{ padding: `0 ${spacing.xl}px`, color: colors.textMuted }}>
            {includeAvslutade ? 'Inga förslag just nu.' : 'Inga aktiva förslag just nu.'}
          </p>
        ) : (
          <ul
            style={{
              listStyle: 'none',
              margin: 0,
              padding: `0 ${spacing.xl}px ${spacing.xxxl}px`,
              display: 'flex',
              flexDirection: 'column',
              gap: spacing.xl,
              maxWidth: 920,
            }}
          >
            {active.map((proposal) => (
              <li key={proposal.id}>
                <ProposalCard proposal={proposal} compact />
                {proposal.voting_active ? (
                  <button
                    type="button"
                    disabled={!proposal.rostlank}
                    onClick={() => {
                      if (!proposal.rostlank) return
                      window.open(proposal.rostlank, '_blank', 'noopener,noreferrer')
                    }}
                    style={{
                      marginTop: spacing.md,
                      padding: `${spacing.sm}px ${spacing.lg}px`,
                      borderRadius: radii.m,
                      border: `1px solid ${colors.borderSubtle}`,
                      background: proposal.rostlank ? colors.primary : colors.surfaceElevated,
                      color: proposal.rostlank ? colors.textOnPrimary : colors.textMuted,
                      cursor: proposal.rostlank ? 'pointer' : 'not-allowed',
                      fontWeight: 600,
                      opacity: proposal.rostlank ? 1 : 0.7,
                    }}
                  >
                    Rösta
                  </button>
                ) : lamnalank ? (
                  <button
                    type="button"
                    onClick={() => setOmforeslaProposal(proposal)}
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
              </li>
            ))}
          </ul>
        )}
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
