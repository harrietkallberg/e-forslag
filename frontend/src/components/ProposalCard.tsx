import type { Proposal } from '../types'

type Props = {
  proposal: Proposal
  compact?: boolean
}

export function ProposalCard({ proposal, compact }: Props) {
  return (
    <article
      style={{
        background: '#ffffff',
        border: '1px solid rgba(0,0,0,0.08)',
        borderRadius: 14,
        padding: compact ? 12 : 16,
        boxShadow: '0 12px 28px rgba(0,0,0,0.12)',
        color: '#0f172a',
        width: compact ? 640 : 900,
        height: compact ? 200 : 320,
        margin: '0 auto',
        boxSizing: 'border-box',
        display: 'flex',
        flexDirection: 'column',
        gap: compact ? 8 : 10,
        flex: '0 0 auto',
        alignSelf: 'center',
      }}
    >
      <h2
        style={{
          margin: 0,
          fontSize: compact ? 16 : 18,
          color: '#0f172a',
          lineHeight: 1.25,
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
      {proposal.summary && (
        <p
          style={{
            margin: 0,
            opacity: 0.9,
            lineHeight: 1.45,
            display: '-webkit-box',
            WebkitLineClamp: compact ? 3 : 4,
            WebkitBoxOrient: 'vertical',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            wordBreak: 'break-word',
          }}
        >
          {proposal.summary}
        </p>
      )}
      <div
        style={{
          display: 'flex',
          gap: 12,
          flexWrap: 'wrap',
          fontSize: 13,
          opacity: 0.9,
          color: '#1f2937',
          marginTop: 'auto',
        }}
      >
        <span>Kommun: {proposal.municipality.toUpperCase()}</span>
        <span>Röster: {proposal.votes}</span>
        <span>Status: {proposal.status}</span>
        <span>Aktiv: {proposal.voting_active ? 'Ja' : 'Nej'}</span>
        <span>Progress: {proposal.progress_num}</span>
        <span>Raw Decision: {proposal.raw_decision}</span>
        <span>Standardized Decision: {proposal.standardized_decision}</span>
      </div>
    </article>
  )
}

