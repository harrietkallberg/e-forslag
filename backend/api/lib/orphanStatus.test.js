import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { orphanPatchForRow } from './orphanStatus.js'

const AT = new Date('2026-09-09T12:00:00.000Z')
const clock = { now: () => AT }

describe('orphanPatchForRow', () => {
  it('delists a leftover Röstning pågår', () => {
    const patch = orphanPatchForRow(
      { raw_decision: null, standardized_decision: 'Röstning pågår' },
      clock,
    )
    assert.equal(patch.delisted_at, AT.toISOString())
  })

  it('keeps leftover Status that is already Avslutat by not delisting', () => {
    const patch = orphanPatchForRow(
      { raw_decision: null, standardized_decision: 'Beslut fattat' },
      clock,
    )
    assert.deepEqual(patch, {})
  })

  it('delists a Förslag with no Status at all', () => {
    const patch = orphanPatchForRow(
      { raw_decision: null, standardized_decision: null },
      clock,
    )
    assert.equal(patch.delisted_at, AT.toISOString())
  })

  it('leaves the raw label the Kommun published alone', () => {
    const patch = orphanPatchForRow(
      { raw_decision: 'Bifallen', standardized_decision: 'Genomförs' },
      clock,
    )
    assert.deepEqual(patch, {})
  })

  it('no longer stamps ADR 0002 sentinel into source-owned raw_decision', () => {
    // The sentinel was how delisting used to be recorded. `delisted_at` is
    // that record now, and `raw_decision` mirrors what the Kommun published
    // (ADR 0008) — which never includes this.
    const patch = orphanPatchForRow(
      { raw_decision: null, standardized_decision: null },
      clock,
    )
    assert.deepEqual(patch, { delisted_at: AT.toISOString() })
  })

  it('never writes a Status column — the view computes Status (ADR 0009)', () => {
    const patch = orphanPatchForRow(
      { raw_decision: null, standardized_decision: null },
      clock,
    )
    assert.equal('standardized_decision' in patch, false)
    assert.equal('progress_num' in patch, false)
    assert.equal(patch.delisted_at, AT.toISOString())
  })

  it('stamps the moment of the determination when no clock is injected', () => {
    const before = Date.now()
    const patch = orphanPatchForRow({ raw_decision: null, standardized_decision: null })
    const at = Date.parse(String(patch.delisted_at))
    assert.ok(at >= before && at <= Date.now())
  })
})
