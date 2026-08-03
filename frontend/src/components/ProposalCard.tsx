import type { Proposal } from '../types'
import { statusLabel, statusTone } from '../lib/status'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, radii, shadows, spacing } from '../theme'

type Props = {
  proposal: Proposal
  compact?: boolean
}

export function ProposalCard({ proposal, compact }: Props) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const label = statusLabel(proposal)
  const tone = statusTone(proposal)

  if (compact) {
    return (
      <article
        style={{
          background: colors.surfaceElevated,
          border: `1px solid ${colors.borderSubtle}`,
          borderRadius: radii.xl,
          padding: spacing.xl,
          color: colors.textDefault,
          width: '100%',
          boxSizing: 'border-box',
          display: 'flex',
          flexDirection: 'column',
          gap: spacing.md,
          boxShadow: shadows.softCardLight(themeMode),
        }}
      >
        <h2
          style={{
            margin: 0,
            fontSize: 15.5,
            fontWeight: 600,
            lineHeight: 1.35,
            wordBreak: 'break-word',
          }}
        >
          {proposal.title}
        </h2>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: spacing.md,
            flexWrap: 'wrap',
            fontSize: 12,
          }}
        >
          <span
            aria-label={`Status: ${label}`}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 6,
              fontWeight: 600,
              color: colors.textDefault,
            }}
          >
            <span
              aria-hidden
              style={{
                width: 7,
                height: 7,
                borderRadius: '50%',
                background: tone,
                flexShrink: 0,
              }}
            />
            {label}
          </span>
          <span style={{ color: colors.textMuted }}>{proposal.votes} röster</span>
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
