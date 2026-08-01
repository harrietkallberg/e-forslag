import { describe, expect, it } from 'vitest'
import { planOmforesla } from './omforesla'

describe('planOmforesla', () => {
  it('copies title and text for the Hemkommun leave form', () => {
    const plan = planOmforesla({
      proposal: {
        title: 'Fler cykelbanor',
        description: 'Bygg cykelbanor längs Strandvägen.',
      },
      hemkommun: {
        proper_name: 'Stockholm',
        lamnalank: 'https://stockholm.example/lamna',
      },
    })

    expect(plan.clipboardText).toContain('Fler cykelbanor')
    expect(plan.clipboardText).toContain('Bygg cykelbanor längs Strandvägen.')
  })

  it('targets the Hemkommun Lämnalänk and names that Hemkommun for confirm', () => {
    const plan = planOmforesla({
      proposal: {
        title: 'Fler cykelbanor',
        summary: 'Kort sammanfattning',
      },
      hemkommun: {
        proper_name: 'Göteborg',
        lamnalank: 'https://goteborg.example/e-forslag',
      },
    })

    expect(plan.hemkommunName).toBe('Göteborg')
    expect(plan.lamnalank).toBe('https://goteborg.example/e-forslag')
  })
})
