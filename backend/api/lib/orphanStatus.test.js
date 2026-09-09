import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { orphanPatchForRow } from './orphanStatus.js'

// What the ETL still sends as `orphan_fallback`. Nothing in the patch is
// taken from it: the Status it names is exactly the one delisting resolves to
// on read, so there is nothing left to stamp (ADR 0008/0009).
const ORPHAN_FALLBACK = {
  standardized_decision: 'Ej längre listad',
}

const AT = new Date('2026-09-09T12:00:00.000Z')
const clock = { now: () => AT }

describe('orphanPatchForRow', () => {
  it('delists a leftover Röstning pågår', () => {
    const patch = orphanPatchForRow(
      { raw_decision: null, standardized_decision: 'Röstning pågår' },
      ORPHAN_FALLBACK,
      clock,
    )
    assert.equal(patch.delisted_at, AT.toISOString())
    assert.equal(patch.raw_decision, 'Ej längre listad')
  })

  it('keeps leftover Status that is already Avslutat by not delisting', () => {
    const patch = orphanPatchForRow(
      { raw_decision: null, standardized_decision: 'Beslut fattat' },
      ORPHAN_FALLBACK,
      clock,
    )
    assert.equal(patch.raw_decision, 'Ej längre listad')
    assert.equal('delisted_at' in patch, false)
  })

  it('delists a Förslag with no Status at all', () => {
    const patch = orphanPatchForRow(
      { raw_decision: null, standardized_decision: null },
      ORPHAN_FALLBACK,
      clock,
    )
    assert.equal(patch.delisted_at, AT.toISOString())
  })

  it('leaves the raw label the Kommun published alone', () => {
    const patch = orphanPatchForRow(
      { raw_decision: 'Bifallen', standardized_decision: 'Genomförs' },
      ORPHAN_FALLBACK,
      clock,
    )
    assert.deepEqual(patch, {})
  })

  it('never writes a Status column — the view computes Status (ADR 0009)', () => {
    const patch = orphanPatchForRow(
      { raw_decision: null, standardized_decision: null },
      { standardized_decision: 'Genomförs ej' },
      clock,
    )
    assert.equal('standardized_decision' in patch, false)
    assert.equal('progress_num' in patch, false)
    assert.equal(patch.delisted_at, AT.toISOString())
  })

  it('stamps the moment of the determination when no clock is injected', () => {
    const before = Date.now()
    const patch = orphanPatchForRow(
      { raw_decision: null, standardized_decision: null },
      ORPHAN_FALLBACK,
    )
    const at = Date.parse(String(patch.delisted_at))
    assert.ok(at >= before && at <= Date.now())
  })
})
