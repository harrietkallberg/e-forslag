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

  it('shows Genomförs as a green visitor chip', () => {
    expect(statusChip(proposal({ standardized_decision: 'Genomförs' }))).toEqual({
      label: 'Genomförs',
      tone: '#16A34A',
    })
  })

  it('shows Genomförs ej as a red visitor chip', () => {
    expect(statusChip(proposal({ standardized_decision: 'Genomförs ej' }))).toEqual({
      label: 'Genomförs ej',
      tone: '#DC2626',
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

  it('does not encode Status from progress_num', () => {
    expect(statusChip(proposal({ progress_num: 3 }))).toBeNull()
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
    expect(statusChip(proposal({ standardized_decision: 'Avslag' }))).toEqual({
      label: 'Genomförs ej',
      tone: '#DC2626',
    })
    expect(statusChip(proposal({ standardized_decision: 'Beslutad' }))).toEqual({
      label: 'Beslut fattat',
      tone: '#7DD3FC',
    })
    expect(statusChip(proposal({ standardized_decision: 'Genomfört' }))).toEqual({
      label: 'Genomförs',
      tone: '#16A34A',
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
    expect(statusChip(proposal({ standardized_decision: 'Avvisad' }))).toEqual({
      label: 'Genomförs ej',
      tone: '#DC2626',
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
