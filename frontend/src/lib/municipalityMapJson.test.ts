import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

type MapRow = { municipality_code: number; safe_name: string | null }

const publicDir = join(dirname(fileURLToPath(import.meta.url)), '../../public')

function loadMap(name: string): MapRow[] {
  return JSON.parse(readFileSync(join(publicDir, name), 'utf8')) as MapRow[]
}

describe('published municipality map JSON (#41)', () => {
  const mapData = loadMap('municipality_map_data.json')
  const inSystemData = loadMap('municipality_map_in_system.json')

  it('does not publish bare goteborg as Göteborg safe_name', () => {
    expect([...mapData, ...inSystemData].filter((row) => row.safe_name === 'goteborg')).toEqual([])
  })

  it('publishes Göteborg (code 1480) as goteborg-1480', () => {
    expect(mapData.find((row) => row.municipality_code === 1480)?.safe_name).toBe('goteborg-1480')
    expect(inSystemData.find((row) => row.municipality_code === 1480)?.safe_name).toBe(
      'goteborg-1480',
    )
  })
})
