import { animate, motion, useMotionValue, useTransform } from 'framer-motion'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { Proposal, SwipeDirection } from '../types'
import { ProposalCard } from './ProposalCard'
import { colors, radii, spacing, typography } from '../theme'

type Props = {
  proposals: Proposal[]
  onSwipe?: (proposal: Proposal, direction: SwipeDirection) => void
  onUndo?: (proposal: Proposal, direction: SwipeDirection) => void
}

type SwipeHistoryItem = {
  index: number
  direction: SwipeDirection
  proposal: Proposal
}

export function CardStack({ proposals, onSwipe, onUndo }: Props) {
  const [index, setIndex] = useState(0)
  const [swipeHistory, setSwipeHistory] = useState<SwipeHistoryItem[]>([])
  const [isAnimating, setIsAnimating] = useState(false)
  const hasLoggedStart = useRef(false)
  const count = proposals.length
  const current = index < count ? proposals[index] : undefined
  const next = index + 1 < count ? proposals[index + 1] : undefined

  const x = useMotionValue(0)
  const rotate = useTransform(x, [-200, 0, 200], [-10, 0, 10])
  const leftOpacity = useTransform(x, [-200, 0], [0.4, 0])
  const rightOpacity = useTransform(x, [0, 200], [0, 0.4])

  const progress = useMemo(() => {
    if (!count) return '0 / 0'
    const currentIndex = current ? index + 1 : index
    return `${currentIndex} / ${count}`
  }, [index, count, current])

  const canUndo = swipeHistory.length > 0 && !isAnimating

  // Log completion when deck is finished
  useEffect(() => {
    if (count > 0 && !current && swipeHistory.length > 0) {
      const totalSwiped = swipeHistory.length
      const totalLiked = swipeHistory.filter((s) => s.direction === 'right').length
      const totalSkipped = swipeHistory.filter((s) => s.direction === 'left').length
      console.log(
        `✅ Deck Complete! Total: ${count} | Swiped: ${totalSwiped} | Liked: ${totalLiked} | Skipped: ${totalSkipped}`
      )
    }
  }, [current, count, swipeHistory])

  // Log when starting (only once)
  useEffect(() => {
    if (count > 0 && index === 0 && current && !hasLoggedStart.current) {
      hasLoggedStart.current = true
      console.log(`🚀 Starting card deck: ${count} cards total`)
    }
  }, [count, index, current])

  const handleDragEnd = (_: unknown, info: { offset: { x: number }; velocity: { x: number } }) => {
    // Prevent swiping while animation is in progress
    if (isAnimating) {
      return
    }

    const { offset, velocity } = info
    const trigger = Math.abs(offset.x) > 120 || Math.abs(velocity.x) > 600
    
    if (!trigger) {
      animate(x, 0, { type: 'spring', stiffness: 260, damping: 22 })
      return
    }

    const direction: SwipeDirection = offset.x > 0 ? 'right' : 'left'
    
    if (current && onSwipe) {
      onSwipe(current, direction)
    }

    if (current) {
      setSwipeHistory((prev) => {
        const newHistory = [...prev, { index, direction, proposal: current }]
        const totalLiked = newHistory.filter((s) => s.direction === 'right').length
        const totalSkipped = newHistory.filter((s) => s.direction === 'left').length
        
        console.log(
          `🃏 Swiped ${direction === 'right' ? '✅ LIKED' : '❌ SKIPPED'}: Card ${index + 1}/${count} | Total: ${newHistory.length} | Liked: ${totalLiked} | Skipped: ${totalSkipped}`
        )
        
        return newHistory
      })
    }

    // Mark animation as in progress
    setIsAnimating(true)

    const targetX = offset.x > 0 ? window.innerWidth : -window.innerWidth

    animate(x, targetX, { duration: 0.22 }).then(() => {
      setIndex((i) => i + 1)
      x.set(0)
      setIsAnimating(false)
    })
  }

  const handleUndo = () => {
    // Prevent undo while animation is in progress or no history
    if (swipeHistory.length === 0 || isAnimating) {
      return
    }

    const lastSwipe = swipeHistory[swipeHistory.length - 1]
    
    console.log(
      `↩️ Undo: ${lastSwipe.direction === 'right' ? 'LIKE' : 'SKIP'} | Card ${lastSwipe.index + 1}/${count} | Remaining: ${swipeHistory.length - 1}`
    )
    
    const previousIndex = lastSwipe.index
    const swipeDirection = lastSwipe.direction

    // Mark animation as in progress
    setIsAnimating(true)

    // Update history first
    setSwipeHistory((prev) => prev.slice(0, -1))
    
    // Set index to previous
    setIndex(previousIndex)
    
    // Animate card sliding back in from the direction it was swiped
    // Use requestAnimationFrame to ensure DOM has updated
    requestAnimationFrame(() => {
      const startX = swipeDirection === 'right' ? window.innerWidth : -window.innerWidth
      x.set(startX)
      
      animate(x, 0, { 
        type: 'spring', 
        stiffness: 260, 
        damping: 32,
        onComplete: () => {
          setIsAnimating(false)
          if (onUndo) {
            onUndo(lastSwipe.proposal, swipeDirection)
          }
        }
      })
    })
  }

  if (!count) {
    return (
      <p style={{ opacity: 0.75, color: colors.textDefault, fontFamily: typography.fontFamily }}>
        Inga förslag hittades.
      </p>
    )
  }

  if (!current) {
    return (
      <div style={{ textAlign: 'center', marginTop: 24 }}>
        <p
          style={{
            opacity: 0.75,
            color: colors.textDefault,
            marginBottom: 16,
            fontFamily: typography.fontFamily,
          }}
        >
          Du har gått igenom alla förslag.
        </p>
        {canUndo && (
          <button 
            onClick={handleUndo}
            type="button"
            style={{
              background: colors.blackSoft,
              color: colors.textDefault,
              border: `1px solid ${colors.blackSoft}`,
              borderRadius: radii.m,
              padding: '8px 12px',
              cursor: 'pointer',
            }}
          >
            Ångra
          </button>
        )}
      </div>
    )
  }

  return (
    <div
      style={{
        position: 'relative',
        minHeight: 360,
        marginTop: 12,
        width: 900,
        maxWidth: '100%',
        marginInline: 'auto',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
      }}
    >
      {next && (
        <motion.div
          key={`next-${next.matter_id}-${index}`}
          aria-hidden
          initial={{ y: 12, opacity: 1, scale: 0.842 }}
          animate={{ 
            y: 12, 
            opacity: 1, 
            scale: 0.842 
          }}
          style={{
            position: 'absolute',
            inset: 0,
            width: '100%',
            zIndex: 0,
            transformOrigin: 'center center',
            willChange: 'transform, opacity',
            pointerEvents: 'none',
          }}
        >
          <div style={{ position: 'relative' }}>
            <ProposalCard proposal={next} />
            <div
              style={{
                position: 'absolute',
                top: 0,
                left: 0,
                right: 0,
                bottom: 0,
                background: colors.surfaceOverlay,
                borderRadius: radii.xl,
                background: colors.surfaceOverlay,
                borderRadius: radii.xl,
                pointerEvents: 'none',
              }}
            />
          </div>
        </motion.div>
      )}

      <motion.div
        key={`current-${current.matter_id}-${index}`}
        initial={index > 0 ? { y: 12, opacity: 0.7, scale: 0.842 } : false}
        animate={{ y: 0, opacity: 1, scale: 1 }}
        transition={{
          type: 'spring',
          stiffness: 300,
          damping: 30,
        }}
        style={{
          position: 'relative',
          zIndex: 2,
          x,
          rotate,
          touchAction: 'pan-y',
          width: '100%',
          pointerEvents: isAnimating ? 'none' : 'auto',
          transformOrigin: 'center center',
          willChange: 'transform, opacity',
        }}
        drag={isAnimating ? false : 'x'}
        dragConstraints={{ left: 0, right: 0 }}
        dragElastic={0.18}
        onDragEnd={handleDragEnd}
      >
        <div style={{ position: 'relative' }}>
          <ProposalCard proposal={current} />
          <motion.div
            initial={index > 0 ? { opacity: 0.5 } : { opacity: 0 }}
            animate={{ opacity: 0 }}
            transition={{
              type: 'spring',
              stiffness: 300,
              damping: 30,
            }}
            style={{
              position: 'absolute',
              top: 0,
              left: 0,
              right: 0,
              bottom: 0,
              background: 'rgba(255, 255, 255, 0.5)',
              borderRadius: 14,
              pointerEvents: 'none',
            }}
          />
          <motion.div
            style={{
              position: 'absolute',
              top: 0,
              left: 0,
              right: 0,
              bottom: 0,
                background: colors.accentRedSoftBg,
                borderRadius: radii.xl,
              pointerEvents: 'none',
              opacity: leftOpacity,
            }}
          />
          <motion.div
            style={{
              position: 'absolute',
              top: 0,
              left: 0,
              right: 0,
              bottom: 0,
                background: colors.accentGreenSoftBg,
                borderRadius: radii.xl,
              pointerEvents: 'none',
              opacity: rightOpacity,
            }}
          />
        </div>
      </motion.div>

      <div
        style={{
          marginTop: 12,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          gap: 16,
          color: colors.textDefault,
          position: 'relative',
          zIndex: 10,
          fontFamily: typography.fontFamily,
        }}
      >
        <button 
          onClick={(e) => {
            e.preventDefault()
            e.stopPropagation()
            handleUndo()
          }}
          onMouseEnter={(e) => {
            if (canUndo) {
              e.currentTarget.style.background = colors.blackSoft
            }
          }}
          onMouseLeave={(e) => {
            if (canUndo) {
              e.currentTarget.style.background = colors.blackSoft
            }
          }}
          disabled={!canUndo} 
          style={{
            background: canUndo ? colors.blackSoft : colors.blackSofter,
            color: colors.textDefault,
            border: `1px solid ${colors.blackSoft}`,
            borderRadius: radii.m,
            padding: '8px 12px',
            cursor: canUndo ? 'pointer' : 'not-allowed',
            opacity: canUndo ? 1 : 0.5,
            position: 'relative',
            zIndex: 10,
            transition: 'background 0.2s',
          }}
          type="button"
        >
          Ångra {swipeHistory.length > 0 && `(${swipeHistory.length})`}
        </button>
        <span style={{ fontSize: 13, opacity: 0.8 }}>{progress}</span>
      </div>
    </div>
  )
}
