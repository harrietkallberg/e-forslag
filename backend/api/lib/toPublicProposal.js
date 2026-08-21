const AKTIVT_STATUS = 'Röstning pågår'

/**
 * Shape a proposals row for the public HTTP API.
 * Exposes Röstlänk when persisted at aggregation; null when missing.
 * Bifogade filer are visitor-visible only on Aktivt förslag (Status
 * Röstning pågår), reduced to {name, url}. Provenance fields stay server-side.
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

  return {
    ...row,
    rostlank: row.rostlank ?? null,
    files,
  }
}