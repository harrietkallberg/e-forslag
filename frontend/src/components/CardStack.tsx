import { animate, motion, useMotionValue, useTransform } from 'framer-motion'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { Proposal, SwipeDirection } from '../types'
import { ProposalCard } from './ProposalCard'
import { getColors, radii, typography } from '../theme'
import { useTheme } from '../hooks/useTheme'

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
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const [index, setIndex] = useState(0)
  const [swipeHistory, setSwipeHistory] = useState<SwipeHistoryItem[]>([])
  const [isAnimating, setIsAnimating] = useState(false)
  
  const count = proposals.length
  const current = index < count ? proposals[index] : undefined
  const next = index + 1 < count ? proposals[index + 1] : undefined

  const x = useMotionValue(0)
  const rotate = useTransform(x, [-200, 0, 200], [-10, 0, 10])
  const leftOpacity = useTransform(x, [-200, 0], [0.4, 0])
  const rightOpacity = useTransform(x, [0, 200], [0, 0.4])

  const progress = useMemo(() => `${current ? index + 1 : index} / ${count}`, [index, count, current])
  const canUndo = swipeHistory.length > 0 && !isAnimating

  const handleDragEnd = (_: any, info: any) => {
    if (isAnimating || !current) return

    const { offset, velocity } = info
    const trigger = Math.abs(offset.x) > 120 || Math.abs(velocity.x) > 600
    
    if (!trigger) {
      animate(x, 0, { type: 'spring', stiffness: 260, damping: 22 })
      return
    }

    const direction: SwipeDirection = offset.x > 0 ? 'right' : 'left'
    onSwipe?.(current, direction)
    setSwipeHistory(prev => [...prev, { index, direction, proposal: current }])

    setIsAnimating(true)
    const targetX = offset.x > 0 ? window.innerWidth : -window.innerWidth

    animate(x, targetX, { duration: 0.25 }).then(() => {
      setIndex(i => i + 1)
      x.set(0)
      setIsAnimating(false)
    })
  }

  const handleUndo = () => {
    if (!canUndo) return
    const lastSwipe = swipeHistory[swipeHistory.length - 1]
    
    setIsAnimating(true)
    setSwipeHistory(prev => prev.slice(0, -1))
    setIndex(lastSwipe.index)
    
    const startX = lastSwipe.direction === 'right' ? window.innerWidth : -window.innerWidth
    x.set(startX)
    
    animate(x, 0, { 
      type: 'spring', 
      stiffness: 260, 
      damping: 32,
      onComplete: () => {
        setIsAnimating(false)
        onUndo?.(lastSwipe.proposal, lastSwipe.direction)
      }
    })
  }

  if (count === 0) {
    return <p style={{ color: colors.textDefault, opacity: 0.6 }}>Inga förslag hittades.</p>
  }

  if (!current) {
    return (
      <div style={{ textAlign: 'center', padding: '40px 0' }}>
        <p style={{ color: colors.textDefault, marginBottom: 20 }}>Du har sett alla förslag!</p>
        {canUndo && (
          <button onClick={handleUndo} style={{ background: colors.accentAmber, border: 'none', padding: '10px 20px', borderRadius: radii.m, cursor: 'pointer' }}>
            Ångra sista svep
          </button>
        )}
      </div>
    )
  }

  return (
    <div style={{ position: 'relative', width: '100%', maxWidth: 450, height: 550, margin: '0 auto' }}>
      {/* Background Card (Next) */}
      {next && (
        <motion.div
          key={`next-${next.id}`} // FIXED: Use next.id
          style={{
            position: 'absolute', inset: 0, zIndex: 0, scale: 0.9, y: 15, opacity: 0.6,
            pointerEvents: 'none'
          }}
        >
          <ProposalCard proposal={next} />
        </motion.div>
      )}

      {/* Foreground Card (Current) */}
      <motion.div
        key={`current-${current.id}`} // FIXED: Use current.id
        style={{
          position: 'absolute', inset: 0, zIndex: 1, x, rotate,
          touchAction: 'none', cursor: 'grab', willChange: 'transform'
        }}
        drag="x"
        dragConstraints={{ left: 0, right: 0 }}
        onDragEnd={handleDragEnd}
      >
        <ProposalCard proposal={current} />
        
        {/* Swipe Overlays */}
        <motion.div style={{ position: 'absolute', inset: 0, borderRadius: radii.xl, background: colors.accentRed, opacity: leftOpacity, pointerEvents: 'none' }} />
        <motion.div style={{ position: 'absolute', inset: 0, borderRadius: radii.xl, background: colors.accentGreen, opacity: rightOpacity, pointerEvents: 'none' }} />
      </motion.div>

      {/* Controls */}
      <div style={{ position: 'absolute', bottom: -60, left: 0, right: 0, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <button 
          onClick={handleUndo} 
          disabled={!canUndo}
          style={{ opacity: canUndo ? 1 : 0.3, background: 'transparent', color: colors.textDefault, border: `1px solid ${colors.borderSoft}`, padding: '8px 16px', borderRadius: radii.m, cursor: canUndo ? 'pointer' : 'default' }}
        >
          Ångra
        </button>
        <span style={{ color: colors.textMuted, fontSize: 14 }}>{progress}</span>
      </div>
    </div>
  )
}
