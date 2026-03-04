import { useState, useRef, useEffect } from 'react'
import type { Proposal } from '../types'
import { useTheme } from '../hooks/useTheme.tsx'
import { getColors, radii, shadows, spacing, typography } from '../theme'

type Props = {
  proposal: Proposal
  compact?: boolean
}

export function ProposalCard({ proposal, compact }: Props) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const [isExpanded, setIsExpanded] = useState(false)
  const [needsExpand, setNeedsExpand] = useState(false)
  const descriptionRef = useRef<HTMLParagraphElement>(null)
  const hasDescription = proposal.description && proposal.description.trim().length > 0
  const collapsedMaxHeight = 120
        // Height used for collapsed cards so most cards appear with the same size initially.
        // We only enforce a minimum height; cards are allowed to grow if title/summary
        // need more space, avoiding any overlap between texts.
  const collapsedCardHeight = compact ? 280 : 320

  useEffect(() => {
    if (hasDescription && descriptionRef.current) {
      const element = descriptionRef.current
      const container = element.parentElement
      
      if (container) {
        // Temporarily set max-height to none to measure full content
        const originalMaxHeight = container.style.maxHeight
        container.style.maxHeight = 'none'
        
        // Measure the actual content height
        const contentHeight = element.scrollHeight
        
        // Restore original max-height
        container.style.maxHeight = originalMaxHeight || `${collapsedMaxHeight}px`
        
        // Only show expand button if content exceeds collapsed height
        setNeedsExpand(contentHeight > collapsedMaxHeight)
      }
    } else {
      setNeedsExpand(false)
    }
  }, [hasDescription, proposal.description, collapsedMaxHeight])

  return (
    <article
      style={{
        background: colors.surfaceElevated,
        border: `1px solid ${colors.borderSubtle}`,
        borderRadius: radii.xl,
        padding: compact ? spacing.lg : spacing.xl,
        boxShadow: shadows.softCard(themeMode),
        color: colors.textDefault,
        width: '100%',
        maxWidth: compact ? 520 : 900,
        minHeight: collapsedCardHeight,
        margin: '0 auto',
        boxSizing: 'border-box',
        display: 'flex',
        flexDirection: 'column',
        gap: compact ? 8 : 10,
        flex: '0 0 auto',
      }}
    >
      {/* Title */}
      <h2
        style={{
          margin: 0,
          fontSize: compact ? 20 : typography.h2.size,
          color: colors.textDefault,
          lineHeight: 1.3,
          display: '-webkit-box',
          WebkitLineClamp: 2,
          WebkitBoxOrient: 'vertical',
          overflow: 'hidden',
          textOverflow: 'ellipsis',
          wordBreak: 'break-word',
        }}
      >
        {proposal.title}
      </h2>

      {/* Summary - smaller text */}
      {proposal.summary && (
        <p
          style={{
            margin: 0,
            fontSize: compact ? 15 : typography.body.size + 2,
            opacity: 0.85,
            lineHeight: 1.6,
            wordBreak: 'break-word',
          }}
        >
          {proposal.summary}
        </p>
      )}

      {/* Description - full text, expandable */}
      {hasDescription && (
        <div
          style={{
            overflow: 'hidden',
            transition: 'max-height 0.3s ease-in-out',
            maxHeight: isExpanded ? '2000px' : collapsedMaxHeight + 'px',
          }}
        >
          <p
            ref={descriptionRef}
            style={{
              margin: 0,
              fontSize: compact ? 15 : typography.body.size + 2,
              opacity: 0.75,
              lineHeight: 1.6,
              wordBreak: 'break-word',
              color: colors.textSubtle,
              // Use line-clamp when collapsed to hide complete lines only
              ...(isExpanded
                ? {
                    display: 'block',
                  }
                : {
                    display: '-webkit-box',
                    WebkitLineClamp: compact ? 5 : 4,
                    WebkitBoxOrient: 'vertical',
                    textOverflow: 'ellipsis',
                  }),
            }}
          >
            {proposal.description}
          </p>
        </div>
      )}

      {/* Expand button - only show if content overflows */}
      {hasDescription && needsExpand && (
        <button
          onClick={(e) => {
            e.stopPropagation()
            setIsExpanded(!isExpanded)
          }}
          style={{
            alignSelf: 'flex-start',
            background: 'transparent',
            border: 'none',
            color: colors.accentBlue,
            cursor: 'pointer',
            padding: '4px 8px',
            marginTop: compact ? -4 : -2,
            display: 'flex',
            alignItems: 'center',
            gap: 6,
            fontSize: 15,
            fontWeight: 500,
          }}
          aria-label={isExpanded ? 'Dölj beskrivning' : 'Visa full beskrivning'}
        >
          <span>{isExpanded ? 'Visa mindre' : 'Visa mer'}</span>
          <svg
            width="20"
            height="20"
            viewBox="0 0 16 16"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            style={{
              transition: 'transform 0.2s ease',
              transform: isExpanded ? 'rotate(180deg)' : 'rotate(0deg)',
            }}
          >
            <path
              d="M4 6L8 10L12 6"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </button>
      )}

      {/* Metadata footer */}
      <div
        style={{
          display: 'flex',
          gap: 12,
          flexWrap: 'wrap',
          fontSize: 14,
          opacity: 0.9,
          color: colors.textMuted,
          marginTop: 'auto',
        }}
      >
        <span>Kommun: {proposal.municipality_safe_name.toUpperCase()}</span>
        <span>Röster: {proposal.votes}</span>
        <span>Aktiv: {proposal.voting_active ? 'Ja' : 'Nej'}</span>
      </div>
    </article>
  )
}

