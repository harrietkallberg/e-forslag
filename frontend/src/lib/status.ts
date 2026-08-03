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

/** Dot/progress color for Status — shared by cards and Förslagsdetalj. */
export function statusTone(proposal: Proposal): string {
  if (proposal.voting_active) return '#2563EB'
  if ((proposal.progress_num ?? 0) <= 1) return '#DC2626'
  if (proposal.progress_num === 2) return '#2563EB'
  if (proposal.progress_num === 3) return '#D97706'
  const decision = (proposal.standardized_decision || '').toLowerCase()
  if (decision.includes('genomför')) return '#16A34A'
  if (decision.includes('avslag') || decision.includes('utreds ej')) return '#DC2626'
  return '#9CA3AF'
}

/** Progress fill width from Status stage (1–4 → 25–100%). */
export function progressPercent(proposal: Proposal): number {
  const stage = proposal.progress_num ?? (proposal.voting_active ? 2 : 1)
  return Math.max(0, Math.min(100, (stage / 4) * 100))
}
