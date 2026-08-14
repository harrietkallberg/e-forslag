import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { orphanPatchForRow } from './orphanStatus.js'

const ORPHAN_FALLBACK = {
  standardized_decision: 'Ej längre listad',
  progress_num: 4,
}

describe('orphanPatchForRow', () => {
  it('overwrites leftover Röstning pågår with Ej längre listad', () => {
    const patch = orphanPatchForRow(
      {
        raw_decision: null,
        standardized_decision: 'Röstning pågår',
        progress_num: 2,
      },
      ORPHAN_FALLBACK,
    )
    assert.equal(patch.standardized_decision, 'Ej längre listad')
    assert.equal(patch.raw_decision, 'Ej längre listad')
    assert.equal('progress_num' in patch, false)
  })

  it('keeps leftover Status that is already Avslutat', () => {
    const patch = orphanPatchForRow(
      {
        raw_decision: null,
        standardized_decision: 'Beslut fattat',
        progress_num: 4,
      },
      ORPHAN_FALLBACK,
    )
    assert.equal(patch.raw_decision, 'Ej längre listad')
    assert.equal('standardized_decision' in patch, false)
    assert.equal('progress_num' in patch, false)
  })

  it('never writes progress_num', () => {
    const patch = orphanPatchForRow(
      { raw_decision: null, standardized_decision: null, progress_num: null },
      ORPHAN_FALLBACK,
    )
    assert.equal(patch.standardized_decision, 'Ej längre listad')
    assert.equal('progress_num' in patch, false)
  })

  it('treats leftover as Status, not progress_num', () => {
    const patch = orphanPatchForRow(
      { raw_decision: null, standardized_decision: null, progress_num: 2 },
      ORPHAN_FALLBACK,
    )
    assert.equal(patch.standardized_decision, 'Ej längre listad')
    assert.equal('progress_num' in patch, false)
  })

  it('sets Status to Ej längre listad even when the mapping fallback differs', () => {
    const patch = orphanPatchForRow(
      { raw_decision: null, standardized_decision: null },
      { standardized_decision: 'Genomförs ej' },
    )
    assert.equal(patch.standardized_decision, 'Ej längre listad')
  })
})
