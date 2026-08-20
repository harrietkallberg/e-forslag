import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  GBG_MUNICIPALITY_SAFE_NAME,
  canonicalMunicipalitySafeName,
} from './municipalitySafeName.js'

describe('Göteborg municipality safe_name (#41)', () => {
  it('maps legacy goteborg to the canonical id', () => {
    assert.equal(canonicalMunicipalitySafeName('goteborg'), 'goteborg-1480')
    assert.equal(canonicalMunicipalitySafeName('goteborg-1480'), GBG_MUNICIPALITY_SAFE_NAME)
  })

  it('leaves other kommuner unchanged', () => {
    assert.equal(canonicalMunicipalitySafeName('falun'), 'falun')
    assert.equal(canonicalMunicipalitySafeName('falun-2080'), 'falun-2080')
  })
})
