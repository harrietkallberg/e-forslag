import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  buildProposalSearchQuery,
  MAX_RESULTS,
  normalizeSearchQuery,
  parseSearchRequest,
} from './proposalSearch.js'

const build = (q, filters = {}) => buildProposalSearchQuery({ q, kommun: null, oppna: false, ...filters })

describe('normalizeSearchQuery', () => {
  it('trims, and refuses what is too short or not one string', () => {
    assert.equal(normalizeSearchQuery('  cykel '), 'cykel')
    for (const raw of [undefined, '', ' ', 'a', ' a ', ['cykel', 'bana'], { a: 1 }]) {
      assert.equal(normalizeSearchQuery(raw), null)
    }
  })

  it('bounds the length of what is searched for', () => {
    assert.equal(normalizeSearchQuery('x'.repeat(5000)).length, 200)
  })
})

describe('buildProposalSearchQuery', () => {
  it('reads only what a visitor may see: the public view, Anslutna kommuner', () => {
    const { text } = build('cykel')
    assert.match(text, /FROM proposals_public p/)
    assert.match(text, /JOIN municipalities m[\s\S]*m\.in_system/)
  })

  it('searches Avslutade as well as Aktiva', () => {
    const { text } = build('cykel')
    const where = text.slice(text.indexOf(' WHERE '), text.indexOf(' ORDER BY '))
    assert.equal(where.includes('voting_active'), false)
  })

  it('requires every word, passed as values and never as SQL', () => {
    const { text, values } = build("cykelbana falun'; DROP TABLE x")
    assert.deepEqual(values, ['%cykelbana%', "%falun';%", '%drop%', '%table%', '%x%'])
    assert.equal(text.includes('cykelbana'), false)
    assert.equal(text.includes('DROP'), false)
    const where = text.slice(text.indexOf(' WHERE '), text.indexOf(' ORDER BY '))
    assert.equal(where.split(' AND ').length, 5)
  })

  it('treats LIKE wildcards in the query as text', () => {
    assert.deepEqual(build('100% a_b c\\d').values, [
      '%100\\%%',
      '%a\\_b%',
      '%c\\\\d%',
    ])
  })

  it('never ranks on Utfall or votes', () => {
    const { text } = build('cykel')
    const order = text.slice(text.indexOf(' ORDER BY '))
    assert.equal(/utfall|votes|standardized_decision/.test(order), false)
  })

  it('caps words and results, and sends no description', () => {
    const { text, values } = build(
      Array.from({ length: 30 }, (_, i) => `ord${i}`).join(' '),
    )
    assert.equal(values.length, 8)
    assert.ok(text.endsWith(`LIMIT ${MAX_RESULTS}`))
    assert.equal(text.slice(0, text.indexOf(' FROM ')).includes('description'), false)
  })
})

describe('filters', () => {
  it('asks for nothing without text or a filter', () => {
    for (const query of [{}, { q: 'a' }, { kommun: ' ' }, { oppna: '0' }, { kommun: ['a', 'b'] }]) {
      assert.equal(parseSearchRequest(query), null)
    }
  })

  it('reads each filter on its own or beside text', () => {
    assert.deepEqual(parseSearchRequest({ kommun: 'falun-2080' }), {
      q: null,
      kommun: 'falun-2080',
      oppna: false,
    })
    assert.deepEqual(parseSearchRequest({ q: 'cykel', oppna: '1' }), {
      q: 'cykel',
      kommun: null,
      oppna: true,
    })
  })

  it('accepts the old Göteborg id (#41)', () => {
    assert.equal(parseSearchRequest({ kommun: 'goteborg' }).kommun, 'goteborg-1480')
  })

  it('narrows text by Kommun and open voting, Kommun as a value', () => {
    const { text, values } = build('cykel', { kommun: 'falun-2080', oppna: true })
    const where = text.slice(text.indexOf(' WHERE '), text.indexOf(' ORDER BY '))
    assert.deepEqual(values, ['%cykel%', 'falun-2080'])
    assert.ok(where.endsWith('AND p.municipality_safe_name = $2 AND p.voting_active'))
  })

  it('lists a Kommun without text, open for voting first', () => {
    const { text, values } = build(null, { kommun: 'falun-2080' })
    assert.deepEqual(values, ['falun-2080'])
    assert.match(text, /WHERE p\.municipality_safe_name = \$1 ORDER BY p\.voting_active DESC, p\.title/)
  })
})
