/** Status omitted from visitor surfaces — not used for inference. */
const OMITTED_STATUSES = new Set([
  'Avvisat utan publicering',
  'Ej längre listad',
])

const TOO_FEW_STATUS = 'Utreds ej, för få röster'

function asVoteCount(votes) {
  const n = Number(votes)
  return Number.isFinite(n) ? n : null
}

/**
 * Infer voting_threshold from archived Förslag after sync.
 * Success: adjacent max (too few) and min (passed), threshold = min, divisible by 5.
 */
export function inferVotingThreshold(proposals) {
  let maxTooFew = null
  let minPassed = null

  for (const row of proposals) {
    const status = row.standardized_decision
    if (!status || OMITTED_STATUSES.has(status)) continue

    const votes = asVoteCount(row.votes)
    if (votes === null) continue

    if (status === TOO_FEW_STATUS) {
      if (maxTooFew === null || votes > maxTooFew) maxTooFew = votes
      continue
    }

    if (minPassed === null || votes < minPassed) minPassed = votes
  }

  if (maxTooFew === null || minPassed === null) {
    return { ok: false, reason: 'missing_bounds' }
  }
  if (minPassed !== maxTooFew + 1) {
    return { ok: false, reason: 'bounds_not_adjacent' }
  }
  if (minPassed % 5 !== 0) {
    return { ok: false, reason: 'not_divisible_by_5' }
  }

  return { ok: true, threshold: minPassed }
}
