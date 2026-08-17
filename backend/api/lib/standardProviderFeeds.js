/**
 * Standard e-tjänst list feeds from operator-entered base_url + service id.
 * Röstlänk uses the same base_url (`{base}/show/{matter_id}`).
 */

export function deriveStandardProviderFeeds(baseUrl, serviceId) {
  const base = String(baseUrl || '').trim()
  const id = String(serviceId || '').trim()
  const normalizedBase = base.endsWith('/') ? base : `${base}/`
  const stem = normalizedBase.replace(/\/$/, '')
  return {
    base_url: normalizedBase,
    active_url: `${stem}/activedata/${id}`,
    archived_url: `${stem}/archiveddata/${id}`,
  }
}
