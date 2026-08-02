import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  countEfterfragan,
  createMemoryEfterfraganStore,
  recordEfterfragan,
} from './efterfragan.js'

function municipalitiesLookup(rows) {
  return {
    async findBySafeName(safeName) {
      return rows.find((r) => r.safe_name === safeName) ?? null
    },
  }
}

describe('Efterfrågan', () => {
  it('records interest for a non-Ansluten kommun', async () => {
    const store = createMemoryEfterfraganStore()
    const municipalities = municipalitiesLookup([
      { safe_name: 'malmo', in_system: false },
    ])

    const result = await recordEfterfragan(
      { municipalities, efterfragan: store },
      { clientToken: 'tok-a', municipalitySafeName: 'malmo' },
    )

    assert.equal(result.recorded, true)
    assert.equal(await countEfterfragan(store, 'malmo'), 1)
  })

  it('counts distinct client tokens, not raw set-events', async () => {
    const store = createMemoryEfterfraganStore()
    const municipalities = municipalitiesLookup([
      { safe_name: 'malmo', in_system: false },
    ])
    const deps = { municipalities, efterfragan: store }

    await recordEfterfragan(deps, {
      clientToken: 'tok-a',
      municipalitySafeName: 'malmo',
    })
    await recordEfterfragan(deps, {
      clientToken: 'tok-a',
      municipalitySafeName: 'malmo',
    })
    await recordEfterfragan(deps, {
      clientToken: 'tok-b',
      municipalitySafeName: 'malmo',
    })

    assert.equal(await countEfterfragan(store, 'malmo'), 2)
  })

  it('does not record Efterfrågan for an Ansluten kommun', async () => {
    const store = createMemoryEfterfraganStore()
    const municipalities = municipalitiesLookup([
      { safe_name: 'falun', in_system: true },
    ])

    const result = await recordEfterfragan(
      { municipalities, efterfragan: store },
      { clientToken: 'tok-a', municipalitySafeName: 'falun' },
    )

    assert.equal(result.recorded, false)
    assert.equal(await countEfterfragan(store, 'falun'), 0)
  })

  it('does not claim verified citizens in the result', async () => {
    const store = createMemoryEfterfraganStore()
    const municipalities = municipalitiesLookup([
      { safe_name: 'malmo', in_system: false },
    ])

    const result = await recordEfterfragan(
      { municipalities, efterfragan: store },
      { clientToken: 'tok-a', municipalitySafeName: 'malmo' },
    )

    assert.equal('citizen' in result, false)
    assert.equal('verified' in result, false)
    assert.equal(typeof result.recorded, 'boolean')
  })
})
