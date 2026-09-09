import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { TOO_FEW_VOTES, WEAK_AGREEMENT, estimateTroskel } from './estimateTroskel.js'
import {
  ADR_0010_COVERAGE,
  ADR_0010_TROSKLAR,
  TROSKEL_CORPUS,
} from './fixtures/troskelCorpus.js'

const TOO_FEW = TOO_FEW_VOTES

/** `[votes, howMany]` pairs back into the rows the estimator takes. */
function expand({ tooFewVotes = [], everythingElse = [] }) {
  const rows = []
  for (const [votes, howMany] of tooFewVotes) {
    for (let i = 0; i < howMany; i++) {
      rows.push({ standardized_decision: TOO_FEW, votes })
    }
  }
  for (const [votes, howMany] of everythingElse) {
    for (let i = 0; i < howMany; i++) {
      rows.push({ standardized_decision: 'Beslut fattat', votes })
    }
  }
  return rows
}

const pct = (confidence) => Number((confidence * 100).toFixed(1))

describe('estimateTroskel — the rule', () => {
  it('finds the bar that separates too-few-votes from everything else', () => {
    const result = estimateTroskel([
      { standardized_decision: TOO_FEW, votes: 12 },
      { standardized_decision: TOO_FEW, votes: 39 },
      { standardized_decision: 'Utredning pågår', votes: 40 },
      { standardized_decision: 'Beslut fattat', votes: 55 },
    ])

    assert.equal(result.ok, true)
    assert.equal(result.threshold, 40)
    assert.equal(result.confidence, 1)
    assert.equal(result.considered, 4)
  })

  it('survives the single anomalous approval that killed the adjacency rule', () => {
    // Norrköping: one *Beslut fattat* at 6 votes. The old rule needed the
    // highest failure and the lowest success to be adjacent, so this one row
    // took the whole Kommun out. The estimate absorbs it as one disagreement.
    const rows = [
      { standardized_decision: 'Beslut fattat', votes: 6 },
      ...Array.from({ length: 20 }, (_, i) => ({
        standardized_decision: TOO_FEW,
        votes: i + 1,
      })),
      ...Array.from({ length: 20 }, (_, i) => ({
        standardized_decision: 'Genomförs',
        votes: 25 + i,
      })),
    ]

    const result = estimateTroskel(rows)

    assert.equal(result.threshold, 25)
    assert.equal(result.agreed, 40)
    assert.equal(result.considered, 41)
  })

  it('reports the share of Förslag it agrees with as confidence', () => {
    const result = estimateTroskel([
      { standardized_decision: TOO_FEW, votes: 10 },
      { standardized_decision: TOO_FEW, votes: 30 },
      { standardized_decision: 'Genomförs', votes: 25 },
      { standardized_decision: 'Genomförs', votes: 40 },
    ])

    // 25 misclassifies the 30-vote failure; nothing does better.
    assert.equal(result.threshold, 25)
    assert.equal(result.agreed, 3)
    assert.equal(result.considered, 4)
    assert.equal(result.confidence, 0.75)
  })

  it('flags a weak agreement share, which usually means a changed Tröskel', () => {
    const strong = estimateTroskel([
      { standardized_decision: TOO_FEW, votes: 10 },
      { standardized_decision: 'Genomförs', votes: 25 },
    ])
    assert.equal(strong.likelyChanged, false)

    const weak = estimateTroskel([
      { standardized_decision: TOO_FEW, votes: 10 },
      { standardized_decision: TOO_FEW, votes: 30 },
      { standardized_decision: 'Genomförs', votes: 25 },
      { standardized_decision: 'Genomförs', votes: 40 },
    ])
    assert.equal(weak.likelyChanged, true)
    assert.ok(weak.confidence < WEAK_AGREEMENT)
  })

  it('takes the smallest of the values that tie on disagreements', () => {
    // 25 misreads the 30-vote failure; 35 misreads the 25-vote success. One
    // disagreement each, and nothing does better — so the smaller wins.
    const result = estimateTroskel([
      { standardized_decision: TOO_FEW, votes: 20 },
      { standardized_decision: TOO_FEW, votes: 30 },
      { standardized_decision: 'Genomförs', votes: 25 },
      { standardized_decision: 'Genomförs', votes: 35 },
    ])

    assert.equal(result.threshold, 25)
    assert.equal(result.agreed, 3)
  })

  it('only proposes a bar some Förslag actually reached', () => {
    // Göteborg in miniature: the highest failure is 193 and the lowest
    // success 200, so 195 and 200 disagree with exactly the same Förslag.
    // 200 is a vote count the Kommun's own Förslag reached; 195 is not, and
    // proposing it would invent a bar no Förslag has ever stood at.
    const result = estimateTroskel([
      { standardized_decision: TOO_FEW, votes: 193 },
      { standardized_decision: 'Genomförs ej', votes: 200 },
    ])

    assert.equal(result.threshold, 200)
  })

  it('counts a Förslag still collecting votes as not-yet-rejected', () => {
    // *Röstning pågår* is not a verdict, but it is evidence. An open Förslag
    // still short of the bar costs the estimate a point of confidence, which
    // is the honest reading — we do not yet know how that Förslag ends.
    const closed = [
      { standardized_decision: TOO_FEW, votes: 10 },
      { standardized_decision: TOO_FEW, votes: 12 },
      { standardized_decision: 'Genomförs', votes: 60 },
      { standardized_decision: 'Genomförs', votes: 65 },
    ]
    assert.deepEqual(
      { ...estimateTroskel(closed) },
      {
        ok: true,
        threshold: 60,
        confidence: 1,
        agreed: 4,
        considered: 4,
        likelyChanged: false,
      },
    )

    const stillVoting = estimateTroskel([
      ...closed,
      { standardized_decision: 'Röstning pågår', votes: 5 },
    ])

    assert.equal(stillVoting.threshold, 60)
    assert.equal(stillVoting.considered, 5)
    assert.equal(stillVoting.agreed, 4)
  })

  it('ignores Förslag with no Status and Förslag with no vote count', () => {
    const result = estimateTroskel([
      { standardized_decision: TOO_FEW, votes: 10 },
      { standardized_decision: 'Genomförs', votes: 25 },
      { standardized_decision: null, votes: 500 },
      { standardized_decision: 'Genomförs', votes: null },
      { standardized_decision: 'Genomförs' },
    ])

    assert.equal(result.threshold, 25)
    assert.equal(result.considered, 2)
  })

  it('declines rather than guessing when the Kommun has no history', () => {
    assert.deepEqual(estimateTroskel([]), { ok: false, reason: 'no_history' })
    assert.deepEqual(
      estimateTroskel([{ standardized_decision: null, votes: 4 }]),
      { ok: false, reason: 'no_history' },
    )
  })

  it('declines when no Förslag has reached even five votes', () => {
    const result = estimateTroskel([
      { standardized_decision: TOO_FEW, votes: 0 },
      { standardized_decision: TOO_FEW, votes: 4 },
    ])

    assert.deepEqual(result, { ok: false, reason: 'no_candidate' })
  })
})

describe('estimateTroskel — ADR 0010 against the corpus', () => {
  for (const [safeName, [threshold, agreement]] of Object.entries(ADR_0010_TROSKLAR)) {
    it(`reproduces ${safeName}: ${threshold} at ${agreement.toFixed(1)}%`, () => {
      const result = estimateTroskel(expand(TROSKEL_CORPUS[safeName]))

      assert.equal(result.ok, true)
      assert.equal(result.threshold, threshold)
      assert.equal(pct(result.confidence), agreement)
    })
  }

  it(`gives ${ADR_0010_COVERAGE.withCandidate} of ${ADR_0010_COVERAGE.kommuner} Kommuner a candidate`, () => {
    const entries = Object.entries(TROSKEL_CORPUS)
    assert.equal(entries.length, ADR_0010_COVERAGE.kommuner)

    const withCandidate = entries.filter(
      ([, history]) => estimateTroskel(expand(history)).ok,
    )

    assert.equal(withCandidate.length, ADR_0010_COVERAGE.withCandidate)
  })

  it('is the external check: Göteborg matches Göteborgsförslagets published 200', () => {
    assert.equal(estimateTroskel(expand(TROSKEL_CORPUS['goteborg-1480'])).threshold, 200)
  })
})
