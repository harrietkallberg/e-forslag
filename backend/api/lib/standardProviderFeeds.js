/**
 * Standard e-tjänst list feeds from operator-entered base_url + service id.
 * Röstlänk uses the same base_url (`{base}/show/{matter_id}`).
 */

export const DEFAULT_ACTIVE_FEED_PATH = 'activedata'
export const DEFAULT_ARCHIVED_FEED_PATH = 'archiveddata'

export function normalizeFeedPath(value, fallback) {
  const raw = value == null ? fallback : String(value).trim()
  if (!raw) throw new Error('Feed path is required')
  if (raw.startsWith('//') || /^[a-z][a-z\d+.-]*:\/\//i.test(raw) || raw.includes('?') || raw.includes('#') || raw.includes('\\')) {
    throw new Error('Feed path must be a relative path without URL, query, or fragment')
  }
  const segments = raw.split('/').filter(Boolean)
  if (segments.length === 0 || segments.some((segment) => {
    try {
      return decodeURIComponent(segment) === '..'
    } catch {
      return true
    }
  })) {
    throw new Error('Feed path must not contain ..')
  }
  return segments.join('/')
}

export function deriveStandardProviderFeeds(baseUrl, serviceId, paths = {}) {
  const base = String(baseUrl || '').trim()
  const id = String(serviceId || '').trim()
  const normalizedBase = base.endsWith('/') ? base : `${base}/`
  const stem = normalizedBase.replace(/\/$/, '')
  const activePath = normalizeFeedPath(paths.activePath, DEFAULT_ACTIVE_FEED_PATH)
  const archivedPath = normalizeFeedPath(paths.archivedPath, DEFAULT_ARCHIVED_FEED_PATH)
  return {
    base_url: normalizedBase,
    active_url: `${stem}/${activePath}/${id}`,
    archived_url: `${stem}/${archivedPath}/${id}`,
  }
}
