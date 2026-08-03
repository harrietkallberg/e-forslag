import type { Proposal } from '../types'
import { progressPercent, statusLabel, statusTone } from '../lib/status'
import { useTheme } from '../hooks/useTheme.tsx'
import { brand, getColors, radii, shadows, spacing } from '../theme'

type Props = {
  proposal: Proposal
  compact?: boolean
  /** Kommun proper name — shown on Hela Sverige; omitted on Kommunsida. */
  municipalityName?: string
}

export function ProposalCard({ proposal, compact, municipalityName }: Props) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const label = statusLabel(proposal)
  const tone = statusTone(proposal)

  if (compact) {
    return (
      <article
        style={{
          background: colors.surfaceElevated,
          border: `1px solid ${brand.border}`,
          borderRadius: radii.xl,
          padding: '16px 18px',
          color: colors.textDefault,
          width: '100%',
          boxSizing: 'border-box',
          display: 'flex',
          alignItems: 'center',
          gap: 16,
          boxShadow: shadows.softCardLight(themeMode),
        }}
      >
        <div style={{ flex: 1, minWidth: 0 }}>
          {proposal.amne ? (
            <span
              style={{
                fontSize: 11,
                fontWeight: 700,
                color: brand.plumDark,
                background: brand.pillBg,
                borderRadius: 20,
                padding: '3px 9px',
              }}
            >
              {proposal.amne}
            </span>
          ) : null}
          {municipalityName ? (
            <div
              style={{
                fontSize: 12,
                fontWeight: 600,
                color: brand.textMuted,
                marginTop: proposal.amne ? 6 : 0,
              }}
            >
              {municipalityName}
            </div>
          ) : null}
          <h2
            style={{
              margin: proposal.amne || municipalityName ? '8px 0 6px' : '0 0 6px',
              fontSize: 15,
              fontWeight: 600,
              lineHeight: 1.35,
              color: brand.text,
              wordBreak: 'break-word',
            }}
          >
            {proposal.title}
          </h2>
          <span style={{ fontSize: 12, color: '#8a7d84' }}>{proposal.votes} röster</span>
        </div>
        <div style={{ flex: '0 0 120px', textAlign: 'right' }}>
          <div
            aria-label={`Status: ${label}`}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 6,
              fontSize: 12,
              fontWeight: 700,
              color: tone,
              marginBottom: 8,
              whiteSpace: 'nowrap',
            }}
          >
            <span
              aria-hidden
              style={{
                width: 7,
                height: 7,
                borderRadius: '50%',
                background: tone,
                display: 'inline-block',
                flexShrink: 0,
              }}
            />
            {label}
          </div>
          <div
            role="progressbar"
            aria-label="Statusprogress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={progressPercent(proposal)}
            style={{
              height: 5,
              borderRadius: 3,
              background: '#F0EDE9',
              overflow: 'hidden',
            }}
          >
            <div
              style={{
                height: '100%',
                borderRadius: 3,
                background: tone,
                width: `${progressPercent(proposal)}%`,
              }}
            />
          </div>
        </div>
      </article>
    )
  }

  return (
    <article
      style={{
        position: 'relative',
        background: colors.surfaceElevated,
        border: `1px solid ${colors.borderSubtle}`,
        borderRadius: radii.xl,
        padding: spacing.xl,
        boxShadow: shadows.softCard(themeMode),
        color: colors.textDefault,
        width: '100%',
        maxWidth: 900,
        minHeight: 320,
        margin: '0 auto',
        boxSizing: 'border-box',
        display: 'flex',
        flexDirection: 'column',
        gap: 0,
      }}
    >
      <h2
        style={{
          margin: 0,
          fontSize: 24,
          color: colors.textDefault,
          lineHeight: 1.3,
          wordBreak: 'break-word',
        }}
      >
        {proposal.title}
      </h2>
      {proposal.summary ? (
        <p style={{ margin: '10px 0 0', fontSize: 17, lineHeight: 1.6, opacity: 0.85 }}>
          {proposal.summary}
        </p>
      ) : null}
      {proposal.description ? (
        <p
          style={{
            margin: '10px 0 0',
            fontSize: 17,
            lineHeight: 1.6,
            color: colors.textSubtle,
          }}
        >
          {proposal.description}
        </p>
      ) : null}
      <div
        style={{
          display: 'flex',
          gap: 12,
          flexWrap: 'wrap',
          fontSize: 14,
          marginTop: 'auto',
          paddingTop: 10,
          color: colors.textMuted,
        }}
      >
        <span
          aria-label={`Status: ${label}`}
          style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontWeight: 600 }}
        >
          <span
            aria-hidden
            style={{ width: 7, height: 7, borderRadius: '50%', background: tone }}
          />
          {label}
        </span>
        <span>{proposal.votes} röster</span>
      </div>
    </article>
  )
}
