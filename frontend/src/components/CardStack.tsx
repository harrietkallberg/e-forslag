import { useMemo, useState } from 'react'
import type { Proposal } from '../types'
import { ProposalCard } from './ProposalCard'

type Props = {
  proposals: Proposal[]
}

export function CardStack({ proposals }: Props) {
  const [index, setIndex] = useState(0)
  const count = proposals.length
  const current = proposals[index]
  const next = proposals[index + 1]

  const progress = useMemo(() => {
    if (!count) return '0 / 0'
    return `${index + 1} / ${count}`
  }, [index, count])

  const goNext = () => setIndex((i) => Math.min(i + 1, count - 1))
  const goPrev = () => setIndex((i) => Math.max(i - 1, 0))

  if (!count) return <p style={{ opacity: 0.75, color: '#0f172a' }}>Inga förslag hittades.</p>

  return (
    <div style={{ position: 'relative', minHeight: 240, marginTop: 12 }}>
      {next && (
        <div
          aria-hidden
          style={{
            position: 'absolute',
            inset: 0,
            transform: 'translateY(12px) scale(0.97)',
            opacity: 0.7,
          }}
        >
          <ProposalCard proposal={next} compact />
        </div>
      )}

      {current && (
        <div style={{ position: 'relative', zIndex: 1 }}>
          <ProposalCard proposal={current} />
        </div>
      )}

      <div
        style={{
          marginTop: 12,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 8,
          color: '#0f172a',
        }}
      >
        <div style={{ display: 'flex', gap: 8 }}>
          <button onClick={goPrev} disabled={index === 0} style={btnStyle(index === 0)}>
            Föregående
          </button>
          <button onClick={goNext} disabled={index >= count - 1} style={btnStyle(index >= count - 1)}>
            Nästa
          </button>
        </div>
        <span style={{ fontSize: 13, opacity: 0.8 }}>{progress}</span>
      </div>
    </div>
  )
}

function btnStyle(disabled: boolean) {
  return {
    background: disabled ? 'rgba(0,0,0,0.06)' : 'rgba(0,0,0,0.12)',
    color: '#0f172a',
    border: '1px solid rgba(0,0,0,0.12)',
    borderRadius: 10,
    padding: '8px 12px',
    cursor: disabled ? 'not-allowed' : 'pointer',
  } as const
}

