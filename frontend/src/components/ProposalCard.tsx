import { useState } from 'react'
import type { Proposal } from '../types'
import { statusLabel } from '../lib/status'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, radii, shadows, spacing, typography } from '../theme'

const FONT_SCALE_MIN = 0.85
const FONT_SCALE_MAX = 1.75
const FONT_SCALE_STEP = 0.1

type Props = {
  proposal: Proposal
  compact?: boolean
  /** When set (e.g. in CardStack), the card uses this exact height so all stacked cards have the same dimensions. */
  fixedHeight?: number
}

export function ProposalCard({ proposal, compact, fixedHeight }: Props) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const [fontScale, setFontScale] = useState(1)
  const hasDescription = proposal.description && proposal.description.trim().length > 0
  const collapsedCardHeight = compact ? 280 : 320
  const useFixedDimensions = compact && fixedHeight != null

  const baseTitleSize = compact ? 20 : typography.h2.size
  const baseBodySize = compact ? 15 : typography.body.size + 2
  const titleSize = Math.round(baseTitleSize * fontScale)
  const bodySize = Math.round(baseBodySize * fontScale)

  const canIncrease = fontScale < FONT_SCALE_MAX
  const canDecrease = fontScale > FONT_SCALE_MIN

  return (
    <article
      style={{
        position: 'relative',
        background: colors.surfaceElevated,
        border: `1px solid ${colors.borderSubtle}`,
        borderRadius: radii.xl,
        padding: compact ? spacing.lg : spacing.xl,
        boxShadow: shadows.softCard(themeMode),
        color: colors.textDefault,
        width: '100%',
        maxWidth: 900,
        ...(useFixedDimensions
          ? { height: fixedHeight, minHeight: fixedHeight, maxHeight: fixedHeight, overflow: 'hidden' }
          : { minHeight: collapsedCardHeight }),
        margin: '0 auto',
        boxSizing: 'border-box',
        display: 'flex',
        flexDirection: 'column',
        gap: 0,
        flex: '0 0 auto',
      }}
    >
      {/* Header: title + font size controls (fixed, not scrollable) */}
      <div
        style={{
          flexShrink: 0,
          display: 'flex',
          alignItems: 'flex-start',
          justifyContent: 'space-between',
          gap: spacing.sm,
        }}
      >
        <h2
          style={{
            margin: 0,
            fontSize: titleSize,
            color: colors.textDefault,
            lineHeight: 1.3,
            wordBreak: 'break-word',
            flex: 1,
            minWidth: 0,
          }}
        >
          {proposal.title}
        </h2>
        {useFixedDimensions && (
          <div
            data-skip-drag
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 2,
              background: themeMode === 'dark' ? 'hsl(38 92% 53% / 0.5)' : 'hsl(38 92% 53% / 0.15)',
              borderRadius: '100px',
              padding: '4px 10px',
              border: `1px solid ${colors.accentAmber}`,
              flexShrink: 0,
            }}
            onClick={(e) => { e.stopPropagation(); e.preventDefault(); }}
            onPointerDown={(e) => e.stopPropagation()}
            onPointerUp={(e) => e.stopPropagation()}
          >
            <button
              type="button"
              aria-label="Minska textstorlek"
              disabled={!canDecrease}
              onClick={(e) => {
                e.stopPropagation();
                e.preventDefault();
                setFontScale((s) => Math.max(FONT_SCALE_MIN, s - FONT_SCALE_STEP));
              }}
              style={{
                width: 28,
                height: 28,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                border: 'none',
                borderRadius: '50%',
                background: 'transparent',
                color: colors.accentAmber,
                cursor: canDecrease ? 'pointer' : 'default',
                opacity: canDecrease ? 1 : 0.4,
              }}
            >
              <MinusIcon />
            </button>
            <button
              type="button"
              aria-label="Öka textstorlek"
              disabled={!canIncrease}
              onClick={(e) => {
                e.stopPropagation();
                e.preventDefault();
                setFontScale((s) => Math.min(FONT_SCALE_MAX, s + FONT_SCALE_STEP));
              }}
              style={{
                width: 28,
                height: 28,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                border: 'none',
                borderRadius: '50%',
                background: 'transparent',
                color: colors.accentAmber,
                cursor: canIncrease ? 'pointer' : 'default',
                opacity: canIncrease ? 1 : 0.4,
              }}
            >
              <PlusIcon />
            </button>
          </div>
        )}
      </div>

      {/* Scrollable area: summary + description only (data-scroll-area so CardStack can skip drag when grabbing scrollbar) */}
      <div
        className="proposal-card-scroll"
        data-scroll-area
        style={{
          flex: 1,
          minHeight: 0,
          marginTop: compact ? 8 : 10,
          overflowY: 'auto',
          overflowX: 'hidden',
          paddingRight: 6,
          marginRight: -6,
          display: 'flex',
          flexDirection: 'column',
          gap: compact ? 8 : 10,
          WebkitOverflowScrolling: 'touch',
          scrollbarColor: `${colors.accentAmber} ${colors.surfaceBase}`,
          scrollbarWidth: 'auto',
        }}
      >
        {proposal.summary && (
          <p
            style={{
              margin: 0,
              fontSize: bodySize,
              opacity: 0.85,
              lineHeight: 1.6,
              wordBreak: 'break-word',
              flexShrink: 0,
            }}
          >
            {proposal.summary}
          </p>
        )}

        {hasDescription && (
          <p
            style={{
              margin: 0,
              fontSize: bodySize,
              opacity: 0.75,
              lineHeight: 1.6,
              wordBreak: 'break-word',
              color: colors.textSubtle,
            }}
          >
            {proposal.description}
          </p>
        )}
      </div>

      {/* Metadata footer - fixed at bottom */}
      <div
        style={{
          display: 'flex',
          gap: 12,
          flexWrap: 'wrap',
          fontSize: 14,
          opacity: 0.9,
          color: colors.textMuted,
          flexShrink: 0,
          paddingTop: compact ? 8 : 10,
        }}
      >
        <span>Kommun: {proposal.municipality_safe_name.toUpperCase()}</span>
        <span>Röster: {proposal.votes}</span>
        <span>{statusLabel(proposal)}</span>
      </div>
    </article>
  )
}

function PlusIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <line x1="12" y1="5" x2="12" y2="19" />
      <line x1="5" y1="12" x2="19" y2="12" />
    </svg>
  )
}

function MinusIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <line x1="5" y1="12" x2="19" y2="12" />
    </svg>
  )
}

