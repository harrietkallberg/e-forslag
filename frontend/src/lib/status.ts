import type { Proposal } from '../types'
import {
  fallbackDecisionMeta,
  lookupStandardizedDecision,
  type StandardizedDecisionMeta,
} from './standardizedDecisions'

export type StatusMeta = StandardizedDecisionMeta

function metaFromProposal(proposal: Proposal): StatusMeta {
  if (proposal.voting_active) {
    return (
      lookupStandardizedDecision('Röstning pågår') ?? {
        label: 'Röstning pågår',
        tone: '#2563EB',
        fill: 50,
      }
    )
  }

  const mapped = lookupStandardizedDecision(proposal.standardized_decision)
  if (mapped) return mapped
  if (proposal.standardized_decision) {
    return fallbackDecisionMeta(proposal.standardized_decision)
  }

  const stage = proposal.progress_num
  if (stage != null) {
    if (stage <= 1) return { label: 'Avvisad', tone: '#DC2626', fill: 25 }
    if (stage === 2) return { label: 'Inkommen', tone: '#2563EB', fill: 50 }
    if (stage === 3) return { label: 'Under beredning', tone: '#D97706', fill: 75 }
  }

  return { label: 'Avgjord', tone: '#9CA3AF', fill: 100 }
}

/** Shared Status label + color for cards, detail view, and landing. */
export function statusMeta(proposal: Proposal): StatusMeta {
  return metaFromProposal(proposal)
}

/** Normalized Status label across kommuner (process axis, not raw municipal jargon). */
export function statusLabel(proposal: Proposal): string {
  return metaFromProposal(proposal).label
}

/** Dot/progress color for Status — shared by cards and Förslagsdetalj. */
export function statusTone(proposal: Proposal): string {
  return metaFromProposal(proposal).tone
}

/** Progress fill width — prefers progress_num when known, else semantic fill from Status. */
export function progressPercent(proposal: Proposal): number {
  const meta = metaFromProposal(proposal)
  const stage = proposal.progress_num
  if (stage != null) {
    return Math.max(0, Math.min(100, (stage / 4) * 100))
  }
  return meta.fill
}
