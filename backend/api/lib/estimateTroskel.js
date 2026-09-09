/**
 * Estimate a Kommun's **Tröskel** from its own history (ADR 0010).
 *
 * A Tröskel is the number of votes a Förslag must reach for the Kommun to
 * take it further. The Kommun owns the value; we only estimate it, and an
 * operator confirms or overrides before it is trusted — see `connectKommun.js`
 * for the stage/confirm split that keeps an estimate from ever being saved as
 * though the Kommun had stated it.
 *
 * ## The rule
 *
 * Every Förslag with a Status carries one bit of evidence: Status
 * *Utreds ej, för få röster* is the Kommun saying "this one did not reach the
 * bar"; every other visible Status is the Kommun not saying that. A candidate
 * Tröskel T predicts the same split — below T is too few, at or above T is
 * not. Score a candidate by how often the two disagree:
 *
 *     (too few, yet votes >= T) + (not too few, yet votes < T)
 *
 * and take the smallest candidate that minimises it, reporting the share of
 * Förslag it agrees with as confidence.
 *
 * This replaces a rule that required the highest failure and the lowest
 * success to be exactly adjacent and divisible by five. That rule succeeded
 * for **zero of 53 Kommuner**: a single anomalous approval — Norrköping has a
 * *Beslut fattat* Förslag at six votes — was enough to poison a Kommun
 * outright. Minimising disagreements absorbs such a row as one point of
 * confidence instead, and recovers a candidate for 49 of the 53.
 *
 * ## Candidates
 *
 * Multiples of five, because Kommuner publish round Trösklar — but only those
 * some Förslag actually reached, i.e. `votes - votes % 5` over the history.
 * The scoring function is flat between neighbouring vote counts, so whole runs
 * of multiples tie; picking the smallest of *all* of them would answer 195 for
 * Göteborg, where the highest failure is 193 and the lowest success 200.
 * Restricting to attested values answers 200, which is
 * Göteborgsförslagets published threshold — the external check that this
 * estimate is right and not merely self-consistent.
 *
 * ## Which Förslag it sees
 *
 * Whatever the caller hands it. `connectKommunStore` reads `proposals_public`,
 * so the population is the visitor view — and that is the right population,
 * not merely the convenient one. The two Status values ADR 0005 keeps off
 * every visitor surface are exactly the two that carry no verdict about votes:
 * *Avvisat utan publicering* is a Förslag rejected before it was ever
 * published, so it never collected any (Göteborg's are all at zero), and
 * *Ej längre listad* means we have no trustworthy municipal outcome at all.
 * Feeding either in only adds disagreements that say nothing about the bar.
 *
 * *Röstning pågår* is included, and counts as "not too few votes". It is not a
 * verdict, but it is evidence: an open Förslag far above the bar shows where
 * the bar is not. One sitting far below costs a point of confidence, which is
 * honest — we do not yet know how it ends.
 *
 * ## Confidence
 *
 * The agreement share is the operator's signal, not decoration. Bollnäs at
 * 99.5% can be accepted on sight; Motala at 88.0% says go and read the
 * Kommun's own page. A weak score usually means the Kommun **changed** its
 * Tröskel during the period covered — not that the estimate is wrong — which
 * is what `likelyChanged` is for.
 */

/** The one Status that says a Förslag did not reach the bar (ADR 0005). */
export const TOO_FEW_VOTES = 'Utreds ej, för få röster'

/** Kommuner publish round Trösklar; candidates are multiples of this. */
export const TROSKEL_STEP = 5

/**
 * Below this agreement share, tell the operator the history probably spans
 * more than one Tröskel. Bollnäs (99.5%) and Östersund (97.5%) sit above it;
 * Motala (88.0%), whose bar visibly moved, sits below.
 */
export const WEAK_AGREEMENT = 0.95

/**
 * @typedef {{ standardized_decision?: string | null, votes?: number | string | null }} HistoryRow
 * @typedef {{ ok: true, threshold: number, confidence: number, agreed: number,
 *             considered: number, likelyChanged: boolean }} Estimate
 * @typedef {{ ok: false, reason: 'no_history' | 'no_candidate' }} NoEstimate
 */

/**
 * One Förslag reduced to the two things the rule reads.
 * @param {HistoryRow} row
 * @returns {{ votes: number, tooFew: boolean } | null}
 */
function toEvidence(row) {
  const status = row.standardized_decision
  if (!status) return null
  const votes = Number(row.votes)
  if (row.votes == null || !Number.isFinite(votes)) return null
  return { votes, tooFew: status === TOO_FEW_VOTES }
}

/**
 * How many Förslag a Tröskel of `threshold` would place on the wrong side.
 * @param {{ votes: number, tooFew: boolean }[]} evidence
 * @param {number} threshold
 */
function disagreements(evidence, threshold) {
  let count = 0
  for (const { votes, tooFew } of evidence) {
    if (tooFew ? votes >= threshold : votes < threshold) count++
  }
  return count
}

/**
 * Estimate a Kommun's Tröskel from its Förslag.
 *
 * @param {HistoryRow[]} proposals the Kommun's history, as `proposals_public`
 *   returns it: `standardized_decision` and `votes`. Rows with neither a
 *   Status nor a vote count carry no evidence and are skipped.
 * @returns {Estimate | NoEstimate}
 */
export function estimateTroskel(proposals) {
  const evidence = []
  for (const row of proposals ?? []) {
    const point = toEvidence(row)
    if (point) evidence.push(point)
  }
  if (evidence.length === 0) return { ok: false, reason: 'no_history' }

  const candidates = [
    ...new Set(evidence.map(({ votes }) => votes - (votes % TROSKEL_STEP))),
  ]
    .filter((candidate) => candidate > 0)
    .sort((a, b) => a - b)
  if (candidates.length === 0) return { ok: false, reason: 'no_candidate' }

  // Ascending, and strictly-better only, so a tie keeps the smallest.
  let best = null
  for (const threshold of candidates) {
    const wrong = disagreements(evidence, threshold)
    if (best === null || wrong < best.wrong) best = { threshold, wrong }
  }

  const agreed = evidence.length - best.wrong
  const confidence = agreed / evidence.length
  return {
    ok: true,
    threshold: best.threshold,
    confidence,
    agreed,
    considered: evidence.length,
    likelyChanged: confidence < WEAK_AGREEMENT,
  }
}
