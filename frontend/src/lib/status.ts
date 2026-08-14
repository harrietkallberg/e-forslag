import type { Proposal } from '../types'
import {
  isOmittedFromVisitor,
  lookupStandardizedDecision,
  type StandardizedDecisionMeta,
} from './standardizedDecisions'

export type StatusMeta = StandardizedDecisionMeta

const ROSTNING_PAGAR: StatusMeta = {
  label: 'Röstning pågår',
  tone: '#2563EB',
}

function metaFromProposal(proposal: Proposal): StatusMeta | null {
  if (isOmittedFromVisitor(proposal.standardized_decision)) return null
  const mapped = lookupStandardizedDecision(proposal.standardized_decision)
  if (mapped) return mapped
  if (proposal.voting_active) return ROSTNING_PAGAR
  return null
}

/** Visitor Status chip: canonical label + color, or null when omitted. */
export function statusChip(
  proposal: Proposal,
): { label: string; tone: string } | null {
  return metaFromProposal(proposal)
}
