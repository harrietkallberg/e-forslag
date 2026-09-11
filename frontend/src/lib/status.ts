import type { Proposal } from '../types'
import {
  isOmittedFromVisitor,
  lookupStandardizedDecision,
  lookupUtfall,
  type StandardizedDecisionMeta,
} from './standardizedDecisions'

export type StatusMeta = StandardizedDecisionMeta

const ROSTNING_PAGAR: StatusMeta = {
  label: 'Röstning pågår',
  tone: '#2563EB',
}

function metaFromProposal(proposal: Proposal): StatusMeta | null {
  // The two hidden Statusar show nothing, whatever else the row carries.
  if (isOmittedFromVisitor(proposal.standardized_decision)) return null
  // One chip per Förslag (ADR 0015): what the Kommun decided, when it said,
  // in place of the Beslut fattat it would otherwise only repeat.
  const utfall = lookupUtfall(proposal.utfall)
  if (utfall) return utfall
  const mapped = lookupStandardizedDecision(proposal.standardized_decision)
  if (mapped) return mapped
  if (proposal.voting_active) return ROSTNING_PAGAR
  return null
}

/** Visitor chip: the Utfall when known, else the Status; null when omitted. */
export function statusChip(
  proposal: Proposal,
): { label: string; tone: string } | null {
  return metaFromProposal(proposal)
}
