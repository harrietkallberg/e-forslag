import { useState } from 'react'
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
  const [copied, setCopied] = useState(false)
  const [copyError, setCopyError] = useState<string | null>(null)

  function plan() {
    return planOmforesla({
      proposal,
      hemkommun: { proper_name: hemkommunName, lamnalank },
    })
  }

  async function copyOnly() {
    await navigator.clipboard.writeText(plan().clipboardText)
    setCopied(true)
    setCopyError(null)
  }

  async function omforesla() {
    const next = plan()
    let copiedOk = false
    try {
      await navigator.clipboard.writeText(next.clipboardText)
      copiedOk = true
    } catch {
      setCopyError('Kunde inte kopiera. Använd Kopiera-knappen och klistra in manuellt.')
    }
    window.open(next.lamnalank, '_blank', 'noopener,noreferrer')
    if (copiedOk) onClose()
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
          Steg 1: kopiera titel och text. Steg 2: öppna Lämnalänk för {hemkommunName} (kopierar
          igen automatiskt).
        </p>
        {copied ? (
          <p style={{ margin: `0 0 ${spacing.lg}px`, color: colors.accentGreen, fontSize: 14 }}>
            Kopierat.
          </p>
        ) : null}
        {copyError ? (
          <p style={{ margin: `0 0 ${spacing.lg}px`, color: colors.errorText, fontSize: 14 }}>
            {copyError}
          </p>
        ) : null}
        <div
          style={{
            display: 'flex',
            gap: spacing.md,
            justifyContent: 'flex-end',
            flexWrap: 'wrap',
          }}
        >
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
            onClick={() => void copyOnly()}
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
            Kopiera
          </button>
          <button
            type="button"
            onClick={() => void omforesla()}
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
            Omföreslå i {hemkommunName}
          </button>
        </div>
      </div>
    </div>
  )
}
