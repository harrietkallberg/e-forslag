const AKTIVT_STATUS = 'Röstning pågår'

// `has_embedding` is not here: it was a PostgREST computed column and is
// dropped with PostgREST (ADR 0007). The others are enrichment columns that
// `proposals_public` mostly does not expose either; the list stays as the
// belt to the view's braces, since this shapes whatever row it is handed.
const INTERNAL_FIELDS = [
  'embedding',
  'needs_embed',
  'content_hash',
  'classification_summary',
  'public_summary',
  'summary_version',
  'summary_source_hash',
  'summary_status',
  'summary_attempts',
  'summary_status_reason',
]

/**
 * Shape a proposals row for the public HTTP API.
 * Exposes Röstlänk when persisted at aggregation; null when missing.
 * Bifogade filer are visitor-visible only on Aktivt förslag (Status
 * Röstning pågår), reduced to {name, url}. Provenance fields stay server-side.
 * Generated public_summary becomes the visitor summary when present; source
 * summary/description are kept as fallbacks and never deleted.
 */
export function toPublicProposal(row) {
  const files =
    row.standardized_decision === AKTIVT_STATUS && Array.isArray(row.files)
      ? row.files
          .filter((file) => file.storage_url)
          .map((file) => ({
            name: file.name,
            url: file.storage_url,
          }))
      : []

  const generated = typeof row.public_summary === 'string' ? row.public_summary.trim() : ''
  const pub = {
    ...row,
    summary: generated || row.summary || null,
    rostlank: row.rostlank ?? null,
    // What the Kommun decided (ADR 0015), beside the Status rather than in
    // place of it: `standardized_decision` keeps its meaning and its name.
    utfall: row.utfall ?? null,
    files,
  }
  for (const key of INTERNAL_FIELDS) {
    delete pub[key]
  }
  return pub
}