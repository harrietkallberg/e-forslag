import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  buildProposalsListQuery,
  votingActiveOnly,
} from './proposalsListFilter.js'

describe('proposalsListFilter', () => {
  it('defaults to Aktiva only', () => {
    assert.equal(votingActiveOnly({}), true)
    assert.equal(votingActiveOnly({ municipality_safe_name: 'falun' }), true)
  })

  it('includes Avslutade when include_avslutade is requested', () => {
    assert.equal(votingActiveOnly({ include_avslutade: 'true' }), false)
    assert.equal(votingActiveOnly({ include_avslutade: true }), false)
  })
})

describe('buildProposalsListQuery', () => {
  it('reads the visitor view, never the proposals table (ADR 0009)', () => {
    const { text } = buildProposalsListQuery({})
    assert.match(text, /FROM proposals_public/)
    assert.equal(/FROM proposals\b/.test(text), false)
  })

  it('shows only Anslutna kommuner, never a staged one (ADR 0010)', () => {
    // A staged Kommun's Förslag are mirrored while an operator decides, and
    // proposals_public has no idea whether the Kommun is Ansluten — it resolves
    // Status per Förslag. Ansluten is a property of the Kommun, so the join is
    // where it belongs, and it is not optional: there is no request shape that
    // drops it.
    for (const query of [{}, { include_avslutade: 'true' }]) {
      const { text } = buildProposalsListQuery(query)
      assert.match(text, /JOIN municipalities m[\s\S]*m\.in_system/)
    }
  })

  it('does not re-implement visibility — the view owns it', () => {
    const { text, values } = buildProposalsListQuery({ include_avslutade: 'true' })
    assert.equal(text.includes('standardized_decision'), false)
    assert.equal(values.includes('Avvisat utan publicering'), false)
    assert.equal(values.includes('Ej längre listad'), false)
  })

  it('restricts to Aktiva by default', () => {
    const { text } = buildProposalsListQuery({})
    assert.match(text, /WHERE p\.voting_active/)
  })

  it('drops the Aktiva filter when Avslutade are requested', () => {
    const { text } = buildProposalsListQuery({ include_avslutade: 'true' })
    assert.equal(text.includes('voting_active'), false)
    assert.equal(text.includes('WHERE'), false)
  })

  it('binds the Kommun rather than interpolating it', () => {
    const { text, values } = buildProposalsListQuery(
      {},
      { municipalitySafeName: 'goteborg-1480' },
    )
    assert.match(text, /municipality_safe_name = \$1/)
    assert.deepEqual(values, ['goteborg-1480'])
  })

  it('applies the limit last, so filtered rows never consume a slot', () => {
    const { text, values } = buildProposalsListQuery(
      {},
      { municipalitySafeName: 'goteborg-1480', limit: 10 },
    )
    assert.match(
      text,
      /WHERE p\.voting_active AND p\.municipality_safe_name = \$1 LIMIT \$2$/,
    )
    assert.deepEqual(values, ['goteborg-1480', 10])
  })

  it('ignores a limit that is not a positive number', () => {
    for (const limit of [undefined, null, 0, -5, Number.NaN]) {
      const { text } = buildProposalsListQuery({}, { limit })
      assert.equal(text.includes('LIMIT'), false, String(limit))
    }
  })
})
