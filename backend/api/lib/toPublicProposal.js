/**
 * Shape a proposals row for the public HTTP API.
 * Exposes Röstlänk when persisted at aggregation; null when missing.
 */
export function toPublicProposal(row) {
  return {
    ...row,
    rostlank: row.rostlank ?? null,
  }
}
