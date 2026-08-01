import type { Proposal } from '../types'
import { planOmforesla } from '../lib/omforesla'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, radii, spacing, typography } from '../theme'

type Props = {
  proposal: Proposal
  hemkommunName: string
  lamnalank: string
  onClose: () => void
}

export function OmforeslaDialog({ proposal, hemkommunName, lamnalank, onClose }: Props) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)

  async function confirm() {
    const plan = planOmforesla({
      proposal,
      hemkommun: { proper_name: hemkommunName, lamnalank },
    })
    await navigator.clipboard.writeText(plan.clipboardText)
    window.open(plan.lamnalank, '_blank', 'noopener,noreferrer')
    onClose()
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="omforesla-title"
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
        <h2 id="omforesla-title" style={{ margin: `0 0 ${spacing.md}px`, fontSize: 20 }}>
          Omföreslå
        </h2>
        <p style={{ margin: `0 0 ${spacing.lg}px`, lineHeight: 1.5, color: colors.textMuted }}>
          Kopierar titel och text, sedan öppnar Lämnalänk för {hemkommunName} så du kan lämna
          förslaget hos kommunen.
        </p>
        <div style={{ display: 'flex', gap: spacing.md, justifyContent: 'flex-end' }}>
          <button
            type="button"
            onClick={onClose}
            style={{
              padding: `${spacing.sm}px ${spacing.lg}px`,
              borderRadius: radii.m,
              border: `1px solid ${colors.borderSubtle}`,
              background: 'transparent',
              color: colors.textDefault,
              cursor: 'pointer',
            }}
          >
            Avbryt
          </button>
          <button
            type="button"
            onClick={() => void confirm()}
            style={{
              padding: `${spacing.sm}px ${spacing.lg}px`,
              borderRadius: radii.m,
              border: 'none',
              background: colors.primary,
              color: colors.textOnPrimary,
              cursor: 'pointer',
              fontWeight: 600,
            }}
          >
            Fortsätt
          </button>
        </div>
      </div>
    </div>
  )
}
