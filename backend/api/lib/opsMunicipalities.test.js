import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  createMemoryOpsMunicipalitiesStore,
  listOpsMunicipalities,
} from './opsMunicipalities.js'

const FALUN = {
  municipality_code: 2080,
  safe_name: 'falun-2080',
  proper_name: 'Falun',
  in_system: true,
  base_url: 'https://sjalvservice.falun.se/forslag/',
  active_url: 'https://sjalvservice.falun.se/forslag/activedata/99',
  archived_url: 'https://sjalvservice.falun.se/forslag/archiveddata/99',
  coordinates: 'M0 0',
}

function trackingStore(seed) {
  const inner = createMemoryOpsMunicipalitiesStore(seed)
  let listed = false
  return {
    listed: () => listed,
    async listAll() {
      listed = true
      return inner.listAll()
    },
  }
}

describe('listOpsMunicipalities', () => {
  it('rejects a missing secret without listing kommuner', async () => {
    const municipalities = trackingStore([FALUN])

    const result = await listOpsMunicipalities(
      { adminSecret: 'correct-secret', municipalities },
      { providedSecret: null },
    )

    assert.equal(result.status, 401)
    assert.equal(municipalities.listed(), false)
    const body = JSON.stringify(result.body)
    assert.equal(body.includes('Falun'), false)
    assert.equal(body.includes('sjalvservice.falun.se'), false)
  })

  it('rejects a wrong secret without listing kommuner', async () => {
    const municipalities = trackingStore([FALUN])

    const result = await listOpsMunicipalities(
      { adminSecret: 'correct-secret', municipalities },
      { providedSecret: 'wrong-secret' },
    )

    assert.equal(result.status, 401)
    assert.equal(municipalities.listed(), false)
    const body = JSON.stringify(result.body)
    assert.equal(body.includes('Falun'), false)
    assert.equal(body.includes('sjalvservice.falun.se'), false)
  })

  it('fails closed when the server has no ADMIN_SECRET', async () => {
    const municipalities = trackingStore([FALUN])

    const result = await listOpsMunicipalities(
      { adminSecret: null, municipalities },
      { providedSecret: 'anything' },
    )

    assert.equal(result.status, 500)
    assert.equal(municipalities.listed(), false)
    const body = JSON.stringify(result.body)
    assert.equal(body.includes('Falun'), false)
  })

  it('lists kommuner with feed URLs when the secret matches', async () => {
    const malmo = {
      municipality_code: 1280,
      safe_name: 'malmo-1280',
      proper_name: 'Malmö',
      in_system: false,
      base_url: null,
      active_url: null,
      archived_url: null,
    }
    const municipalities = trackingStore([FALUN, malmo])

    const result = await listOpsMunicipalities(
      { adminSecret: 'correct-secret', municipalities },
      { providedSecret: 'correct-secret' },
    )

    assert.equal(result.status, 200)
    assert.equal(municipalities.listed(), true)
    assert.deepEqual(result.body, [
      {
        municipality_code: 2080,
        safe_name: 'falun-2080',
        proper_name: 'Falun',
        in_system: true,
        base_url: 'https://sjalvservice.falun.se/forslag/',
        active_url: 'https://sjalvservice.falun.se/forslag/activedata/99',
        archived_url: 'https://sjalvservice.falun.se/forslag/archiveddata/99',
      },
      {
        municipality_code: 1280,
        safe_name: 'malmo-1280',
        proper_name: 'Malmö',
        in_system: false,
        base_url: null,
        active_url: null,
        archived_url: null,
      },
    ])
  })
})
