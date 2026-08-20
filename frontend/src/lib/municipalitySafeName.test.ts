import { describe, expect, it } from 'vitest'
import {
  GBG_MUNICIPALITY_SAFE_NAME,
  canonicalMunicipalitySafeName,
  municipalitySafeNamesMatch,
} from './municipalitySafeName'

describe('Göteborg municipality safe_name (#41)', () => {
  it('maps legacy goteborg to the canonical id', () => {
    expect(canonicalMunicipalitySafeName('goteborg')).toBe('goteborg-1480')
    expect(canonicalMunicipalitySafeName('goteborg-1480')).toBe(GBG_MUNICIPALITY_SAFE_NAME)
  })

  it('leaves other kommuner unchanged', () => {
    expect(canonicalMunicipalitySafeName('falun')).toBe('falun')
    expect(canonicalMunicipalitySafeName('falun-2080')).toBe('falun-2080')
  })

  it('treats legacy and canonical Göteborg ids as the same Kommun', () => {
    expect(municipalitySafeNamesMatch('goteborg', 'goteborg-1480')).toBe(true)
    expect(municipalitySafeNamesMatch('goteborg-1480', 'goteborg-1480')).toBe(true)
    expect(municipalitySafeNamesMatch('goteborg', 'falun')).toBe(false)
  })
})
