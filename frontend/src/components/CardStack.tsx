import { animate, motion, useMotionValue, useTransform } from 'framer-motion'
import { useMemo, useState } from 'react'
import type { Proposal, SwipeDirection } from '../types'
import { ProposalCard } from './ProposalCard'
import { getColors, radii } from '../theme'
import { useTheme } from '../hooks/useTheme'

type Props = {
  proposals: Proposal[]
  onSwipe?: (proposal: Proposal, direction: SwipeDirection) => void
  onUndo?: (proposal: Proposal, direction: SwipeDirection) => void
  onTap?: (proposal: Proposal) => void
}

type SwipeHistoryItem = {
  index: number
  direction: SwipeDirection
  proposal: Proposal
}

export function CardStack({ proposals, onSwipe, onUndo, onTap }: Props) {
  const { themeMode } = useTheme()
  const colors = getColors(themeMode)
  const [index, setIndex] = useState(0)
  const [swipeHistory, setSwipeHistory] = useState<SwipeHistoryItem[]>([])
  const [isAnimating, setIsAnimating] = useState(false)
  
  const count = proposals.length
  const current = index < count ? proposals[index] : undefined
  const next = index + 1 < count ? proposals[index + 1] : undefined

  // MOTION VALUES
  const x = useMotionValue(0)
  const y = useMotionValue(0)

  // TRANSFORMS
  const rotate = useTransform(x, [-200, 0, 200], [-10, 0, 10])
  const leftOpacity = useTransform(x, [-200, 0], [0.4, 0])
  const rightOpacity = useTransform(x, [0, 200], [0, 0.4])

  const progress = useMemo(() => `${current ? index + 1 : index} / ${count}`, [index, count, current])
  const canUndo = swipeHistory.length > 0 && !isAnimating

  /**
   * TRIGGER SWIPE (Smooth Acceleration)
   * Uses a symmetric sigmoid curve to mimic the "reverse" of the undo braking.
   */
  const triggerSwipe = (direction: SwipeDirection) => {
    if (isAnimating || !current) return
    setIsAnimating(true)

    const targetX = direction === 'right' ? window.innerWidth * 1.5 : -window.innerWidth * 1.5
    const targetY = 160 


    Promise.all([
      animate(x, targetX, { type: 'tween', ease: [0.45, 0, 0.55, 1], duration: 0.7 }),
      animate(y, targetY, { type: 'tween', ease: [0.45, 0, 0.55, 1], duration: 0.7 })
    ]).then(() => {
      onSwipe?.(current, direction)
      setSwipeHistory(prev => [...prev, { index, direction, proposal: current }])
      setIndex(i => i + 1)
      
      x.set(0)
      y.set(0)
      setIsAnimating(false)
    })
  }

  const handleDragEnd = (_: any, info: any) => {
    if (isAnimating || !current) return
    const { offset } = info
    
    // Threshold to trigger the exit
    if (Math.abs(offset.x) > 100) {
      const direction: SwipeDirection = offset.x > 0 ? 'right' : 'left'
      triggerSwipe(direction)
    } else {
      // Soft snap back to center
      animate(x, 0, { type: 'spring', stiffness: 180, damping: 28 })
      animate(y, 0, { type: 'spring', stiffness: 180, damping: 28 })
    }
  }

  const handleUndo = () => {
    if (!canUndo) return
    const lastSwipe = swipeHistory[swipeHistory.length - 1]
    
    setIsAnimating(true)
    setSwipeHistory(prev => prev.slice(0, -1))
    setIndex(lastSwipe.index)
    
    const startX = lastSwipe.direction === 'right' ? window.innerWidth : -window.innerWidth
    x.set(startX)
    y.set(100) 
    
    // Magnetic return feel
    Promise.all([
      animate(x, 0, { type: 'spring', stiffness: 180, damping: 28 }),
      animate(y, 0, { type: 'spring', stiffness: 180, damping: 28 })
    ]).then(() => {
      setIsAnimating(false)
      onUndo?.(lastSwipe.proposal, lastSwipe.direction)
    })
  }

  if (count === 0) return <p style={{ color: colors.textDefault, opacity: 0.6 }}>Inga förslag hittades.</p>

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', width: '100%', maxWidth: 450, margin: '0 auto', paddingBottom: 120 }}>
      <div style={{ position: 'relative', width: '100%', height: 500 }}>
        {/* Next Card (Preview) */}
        {next && (
          <motion.div
            key={`next-${next.id}`}
            style={{ position: 'absolute', inset: 0, zIndex: 0, scale: 0.94, y: 8, opacity: 0.4, pointerEvents: 'none' }}
          >
            <ProposalCard proposal={next} />
          </motion.div>
        )}

        {/* Current Interactive Card */}
        {current && (
          <motion.div
            key={`current-${current.id}`}
            style={{ 
              position: 'absolute', inset: 0, zIndex: 1, x, y, rotate, 
              touchAction: 'none', cursor: 'pointer', willChange: 'transform' 
            }}
            drag="x"
            dragConstraints={{ left: 0, right: 0 }}
            onDragEnd={handleDragEnd}
            whileTap={{ scale: 0.98 }}
            onTap={() => {
              if (!isAnimating) onTap?.(current)
            }}
          >
            <ProposalCard proposal={current} />
            <motion.div style={{ position: 'absolute', inset: 0, borderRadius: radii.xl, background: colors.accentRed, opacity: leftOpacity, pointerEvents: 'none' }} />
            <motion.div style={{ position: 'absolute', inset: 0, borderRadius: radii.xl, background: colors.accentGreen, opacity: rightOpacity, pointerEvents: 'none' }} />
          </motion.div>
        )}
      </div>

      {/* Pill-shaped Control Bar */}
      <div style={{ 
        marginTop: 50, background: '#FFFFFF', padding: '10px 16px', borderRadius: '100px',
        display: 'flex', alignItems: 'center', gap: 16, boxShadow: '0 8px 30px rgba(0,0,0,0.08)', zIndex: 10
      }}>
        <ControlButton variant="no" onClick={() => triggerSwipe('left')} disabled={!current || isAnimating} />
        
        <button onClick={handleUndo} disabled={!canUndo} style={{ opacity: canUndo ? 0.7 : 0.15, background: 'transparent', border: 'none', cursor: canUndo ? 'pointer' : 'default', padding: '0 10px' }}>
          <UndoIcon />
        </button>

        <ControlButton variant="yes" onClick={() => triggerSwipe('right')} disabled={!current || isAnimating} />
      </div>

      <div style={{ marginTop: 24 }}>
        <span style={{ color: colors.textMuted, fontSize: 13, fontWeight: 600 }}>{progress}</span>
      </div>
    </div>
  )
}

function ControlButton({ variant, onClick, disabled }: { variant: 'yes' | 'no', onClick: () => void, disabled: boolean }) {
  const isYes = variant === 'yes'
  const bgColor = isYes ? '#B8005D' : '#F9A852' 
  
  return (
    <motion.button
      whileHover={!disabled ? { scale: 1.06 } : {}}
      whileTap={!disabled ? { scale: 0.94 } : {}}
      onClick={onClick}
      disabled={disabled}
      style={{
        width: 58, height: 58, borderRadius: '50%', border: 'none',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        cursor: disabled ? 'default' : 'pointer', background: bgColor,
        color: '#FFFFFF', opacity: disabled ? 0.6 : 1, transition: 'background 0.3s ease'
      }}
    >
      {isYes ? <HeartIcon /> : <CloseIcon />}
    </motion.button>
  )
}

const CloseIcon = () => <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>

const HeartIcon = () => (
  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" style={{ display: 'block', shapeRendering: 'geometricPrecision' }}>
    <path d="M20.8 4.6a5.5 5.5 0 0 0-7.7 0l-1.1 1-1.1-1a5.5 5.5 0 0 0-7.7 7.8l1.1 1L12 21l7.7-7.6 1.1-1a5.5 5.5 0 0 0 0-7.8z" />
  </svg>
)

const UndoIcon = () => <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#4A4A4A" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"></path><path d="M3 3v5h5"></path></svg>