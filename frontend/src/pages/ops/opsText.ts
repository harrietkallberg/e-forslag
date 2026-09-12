/**
 * "1 omappad", "3 omappade": hur många av en kommuns råetiketter som ingen har
 * mappat — var och en döljer sina Förslag för besökare (ADR 0009). Samma ord i
 * kommunlistan och i Beslutsmappningens väljare.
 */
export function formatUnmapped(count: number): string {
  return count === 1 ? '1 omappad' : `${count} omappade`
}
