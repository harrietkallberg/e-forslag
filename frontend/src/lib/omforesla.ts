import type { Proposal } from '../types'

export type OmforeslaProposal = Pick<Proposal, 'title'> & {
  summary?: string
  description?: string
}

export type OmforeslaHemkommun = {
  proper_name: string
  lamnalank: string
}

export type OmforeslaPlan = {
  /** Title + body text for clipboard */
  clipboardText: string
  /** Display name shown in the brief confirm */
  hemkommunName: string
  /** Hemkommun Lämnalänk to open */
  lamnalank: string
}

/** Plan the Omföreslå action: copy title+text, confirm Hemkommun, open Lämnalänk. */
export function planOmforesla(input: {
  proposal: OmforeslaProposal
  hemkommun: OmforeslaHemkommun
}): OmforeslaPlan {
  const body = input.proposal.description?.trim() || input.proposal.summary?.trim() || ''
  const clipboardText = body
    ? `${input.proposal.title}\n\n${body}`
    : input.proposal.title

  return {
    clipboardText,
    hemkommunName: input.hemkommun.proper_name,
    lamnalank: input.hemkommun.lamnalank,
  }
}
