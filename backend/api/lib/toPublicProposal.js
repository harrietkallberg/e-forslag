/**
 * Shape a proposals row for the public HTTP API.
 * Exposes Röstlänk when persisted at aggregation; null when missing.
 * Attachments ("Bifogade filer") are reduced to {name, url} — internal
 * provenance fields (source_url, storage_path) from the storage-mirroring
 * step stay server-side only.
 */
export function toPublicProposal(row) {
  return {
    ...row,
    rostlank: row.rostlank ?? null,
    files: Array.isArray(row.files)
      ? row.files.map((file) => ({
          name: file.name,
          url: file.storage_url ?? null,
        }))
      : [],
  }
}