import type { CSSProperties, ReactNode } from 'react'
import type { Proposal } from '../types'
import { statusLabel } from '../lib/status'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, radii, spacing } from '../theme'

type Props = {
  proposal: Proposal
  onClose: () => void
  actions?: ReactNode
  /** Optional eyebrow above Status (e.g. municipality name on Hela Sverige). */
  eyebrow?: string
  /** Progress bar belongs in Förslagsdetalj only — never on cards. */
  showProgress?: boolean
  style?: CSSProperties
}

function progressPercent(proposal: Proposal): number {
  const stage = proposal.progress_num ?? (proposal.voting_active ? 2 : 1)
  return Math.max(0, Math.min(100, (stage / 4) * 100))
}

export function Forslagsdetalj({
  proposal,
  onClose,
  actions,
  eyebrow,
  showProgress = false,
  style,
}: Props) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)

  return (
    <section
      role="region"
      aria-label="Förslagsdetalj"
      style={{
        padding: spacing.xl,
        borderRadius: radii.xl,
        border: `1px solid ${colors.borderSubtle}`,
        background: colors.surfaceElevated,
        color: colors.textDefault,
        ...style,
      }}
    >
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          gap: spacing.md,
          alignItems: 'flex-start',
          marginBottom: spacing.md,
        }}
      >
        <div>
          {eyebrow ? (
            <p style={{ margin: `0 0 ${spacing.xs}px`, color: colors.textMuted, fontSize: 14 }}>
              {eyebrow}
            </p>
          ) : null}
          <p style={{ margin: 0, color: colors.textMuted, fontSize: 14 }}>
            {statusLabel(proposal)} · {proposal.votes} röster
          </p>
        </div>
        <button
          type="button"
          aria-label="Stäng detalj"
          onClick={onClose}
          style={{
            border: 'none',
            background: colors.surfaceBase,
            color: colors.textDefault,
            width: 32,
            height: 32,
            borderRadius: '50%',
            cursor: 'pointer',
            fontSize: 18,
            lineHeight: 1,
          }}
        >
          ×
        </button>
      </div>

      <h2 style={{ margin: `0 0 ${spacing.md}px`, fontSize: 22, lineHeight: 1.3 }}>
        {proposal.title}
      </h2>
      {proposal.summary ? (
        <p style={{ margin: `0 0 ${spacing.md}px`, lineHeight: 1.6 }}>{proposal.summary}</p>
      ) : null}
      {proposal.description ? (
        <p style={{ margin: 0, lineHeight: 1.6, color: colors.textSubtle }}>
          {proposal.description}
        </p>
      ) : null}

      {showProgress ? (
        <div style={{ marginTop: spacing.lg }}>
          <div
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={progressPercent(proposal)}
            aria-label="Statusprogress"
            style={{
              height: 6,
              borderRadius: 999,
              background: colors.borderSubtle,
              overflow: 'hidden',
            }}
          >
            <div
              style={{
                width: `${progressPercent(proposal)}%`,
                height: '100%',
                background: colors.primary,
              }}
            />
          </div>
        </div>
      ) : null}

      {actions ? (
        <div
          style={{
            display: 'flex',
            gap: spacing.md,
            marginTop: spacing.xl,
            flexWrap: 'wrap',
          }}
        >
          {actions}
        </div>
      ) : null}
    </section>
  )
}
