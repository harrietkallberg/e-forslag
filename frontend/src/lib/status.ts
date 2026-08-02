import type { Proposal } from '../types'

/** Normalized Status label across kommuner (process axis, not raw municipal jargon). */
export function statusLabel(proposal: Proposal): string {
  if (proposal.voting_active) return 'Röstning pågår'
  if ((proposal.progress_num ?? 0) <= 1) return 'Avvisad'
  if (proposal.progress_num === 2) return 'Inkommen'
  if (proposal.progress_num === 3) return 'Under beredning'
  const decision = (proposal.standardized_decision || '').toLowerCase()
  if (decision.includes('genomför')) return 'Genomförs'
  if (decision.includes('avslag') || decision.includes('utreds ej')) return 'Avslutad'
  return 'Avgjord'
}
