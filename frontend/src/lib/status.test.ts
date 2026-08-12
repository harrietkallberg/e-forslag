import { describe, expect, it } from 'vitest'
import { progressPercent, statusLabel, statusTone } from './status'
import type { Proposal } from '../types'

function proposal(overrides: Partial<Proposal> = {}): Proposal {
  return {
    matter_id: '1',
    title: 'Test',
    votes: 0,
    voting_active: false,
    ...overrides,
  }
}

describe('status', () => {
  it('uses standardized_decision for Avslag', () => {
    const p = proposal({ standardized_decision: 'Avslag', progress_num: null })
    expect(statusLabel(p)).toBe('Avslutad')
    expect(statusTone(p)).toBe('#DC2626')
    expect(progressPercent(p)).toBe(100)
  })

  it('shows distinct label for Ej längre listad', () => {
    const p = proposal({ standardized_decision: 'Ej längre listad', progress_num: null })
    expect(statusLabel(p)).toBe('Ej längre listad')
    expect(progressPercent(p)).toBe(100)
  })

  it('does not treat null progress_num as Avvisad when standardized_decision is set', () => {
    const p = proposal({ standardized_decision: 'Genomförs', progress_num: null })
    expect(statusLabel(p)).toBe('Genomförs')
  })

  it('falls back to progress_num ladder when standardized_decision is missing', () => {
    expect(statusLabel(proposal({ progress_num: 3 }))).toBe('Under beredning')
    expect(statusLabel(proposal({ progress_num: 1 }))).toBe('Avvisad')
  })

  it('uses unknown standardized_decision as label', () => {
    const p = proposal({ standardized_decision: 'Ny beslutstyp', progress_num: null })
    expect(statusLabel(p)).toBe('Ny beslutstyp')
  })
})
