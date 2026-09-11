import { describe, expect, it } from 'vitest'
import { statusChip } from './status'
import type { Proposal } from '../types'

function proposal(overrides: Partial<Proposal> = {}): Proposal {
  return {
    id: '1',
    municipality_safe_name: 'falun',
    matter_id: '1',
    title: 'Test',
    votes: 0,
    voting_active: false,
    ...overrides,
  }
}

describe('visitor Status chip', () => {
  it('shows Beslut fattat as a light-blue visitor chip', () => {
    expect(statusChip(proposal({ standardized_decision: 'Beslut fattat' }))).toEqual({
      label: 'Beslut fattat',
      tone: '#7DD3FC',
    })
  })

  it('shows Röstning pågår as a blue visitor chip', () => {
    expect(statusChip(proposal({ standardized_decision: 'Röstning pågår' }))).toEqual({
      label: 'Röstning pågår',
      tone: '#2563EB',
    })
  })

  it('shows Utredning pågår as an orange visitor chip', () => {
    expect(statusChip(proposal({ standardized_decision: 'Utredning pågår' }))).toEqual({
      label: 'Utredning pågår',
      tone: '#D97706',
    })
  })

  it('shows Utreds ej, för få röster as a grey visitor chip', () => {
    expect(
      statusChip(proposal({ standardized_decision: 'Utreds ej, för få röster' })),
    ).toEqual({
      label: 'Utreds ej, för få röster',
      tone: '#9CA3AF',
    })
  })

  it('has no visitor chip for Avvisat utan publicering', () => {
    expect(
      statusChip(proposal({ standardized_decision: 'Avvisat utan publicering' })),
    ).toBeNull()
  })

  it('has no visitor chip for Ej längre listad', () => {
    expect(
      statusChip(proposal({ standardized_decision: 'Ej längre listad' })),
    ).toBeNull()
  })

  it('does not let voting_active override a visible Status', () => {
    expect(
      statusChip(
        proposal({
          voting_active: true,
          standardized_decision: 'Beslut fattat',
        }),
      ),
    ).toEqual({
      label: 'Beslut fattat',
      tone: '#7DD3FC',
    })
  })

  it('maps unconverted legacy Status to the canonical visitor chip', () => {
    expect(statusChip(proposal({ standardized_decision: 'Beslutad' }))).toEqual({
      label: 'Beslut fattat',
      tone: '#7DD3FC',
    })
    expect(statusChip(proposal({ standardized_decision: 'Inkommen' }))).toEqual({
      label: 'Röstning pågår',
      tone: '#2563EB',
    })
    expect(
      statusChip(proposal({ standardized_decision: 'Under beredning' })),
    ).toEqual({
      label: 'Utredning pågår',
      tone: '#D97706',
    })
    expect(statusChip(proposal({ standardized_decision: 'Utreds ej' }))).toEqual({
      label: 'Utreds ej, för få röster',
      tone: '#9CA3AF',
    })
    expect(
      statusChip(proposal({ standardized_decision: 'För få röster' })),
    ).toEqual({
      label: 'Utreds ej, för få röster',
      tone: '#9CA3AF',
    })
  })
})

describe('visitor Utfall chip (ADR 0015)', () => {
  function decided(utfall: string | null): Proposal {
    return proposal({ standardized_decision: 'Beslut fattat', utfall })
  }

  it('shows Genomförs as a green chip in place of Beslut fattat', () => {
    expect(statusChip(decided('Genomförs'))).toEqual({
      label: 'Genomförs',
      tone: '#16A34A',
    })
  })

  it('shows Genomförs delvis as a light-green chip', () => {
    expect(statusChip(decided('Genomförs delvis'))).toEqual({
      label: 'Genomförs delvis',
      tone: '#86EFAC',
    })
  })

  it('shows Tas med i framtida planering as a yellow chip', () => {
    expect(statusChip(decided('Tas med i framtida planering'))).toEqual({
      label: 'Tas med i framtida planering',
      tone: '#FACC15',
    })
  })

  it('shows Genomförs ej as a red chip', () => {
    expect(statusChip(decided('Genomförs ej'))).toEqual({
      label: 'Genomförs ej',
      tone: '#DC2626',
    })
  })

  it('falls back to the Status when the Kommun stated no outcome', () => {
    expect(statusChip(decided(null))).toEqual({
      label: 'Beslut fattat',
      tone: '#7DD3FC',
    })
  })

  it('falls back to the Status for an Utfall it has no colour for', () => {
    expect(statusChip(decided('Bifall'))).toEqual({
      label: 'Beslut fattat',
      tone: '#7DD3FC',
    })
  })

  it('shows no chip for the two hidden Statusar, whatever the Utfall', () => {
    for (const status of ['Avvisat utan publicering', 'Ej längre listad']) {
      expect(
        statusChip(proposal({ standardized_decision: status, utfall: 'Genomförs' })),
      ).toBeNull()
    }
  })
})
