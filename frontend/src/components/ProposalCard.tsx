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
      }}
    >
      <h2 style={{ margin: '0 0 8px', fontSize: compact ? 16 : 18, color: '#0f172a' }}>
        {proposal.title}
      </h2>
      {proposal.summary && (
        <p style={{ margin: '0 0 10px', opacity: 0.9, lineHeight: 1.45 }}>
          {proposal.summary}
        </p>
      )}
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', fontSize: 13, opacity: 0.9, color: '#1f2937' }}>
        <span>Kommun: {proposal.municipality.toUpperCase()}</span>
        <span>Röster: {proposal.votes}</span>
        <span>Status: {proposal.status}</span>
        <span>Aktiv: {proposal.proposal_active ? 'Ja' : 'Nej'}</span>
      </div>
    </article>
  )
}

