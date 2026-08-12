/**
 * Visitor-facing Status metadata keyed by standardized_decision from decision_mappings.
 * Keep in sync when new standardized_decision values are added in Supabase.
 */
export type StandardizedDecisionMeta = {
  /** Label shown on cards and Förslagsdetalj */
  label: string
  /** Dot / progress-bar color */
  tone: string
  /** Progress bar fill 0–100 when progress_num is unknown (null) */
  fill: number
}

/** Canonical keys match decision_mappings.standardized_decision values exactly. */
export const STANDARDIZED_DECISION_META: Record<string, StandardizedDecisionMeta> = {
  'Röstning pågår': { label: 'Röstning pågår', tone: '#2563EB', fill: 50 },
  Inkommen: { label: 'Inkommen', tone: '#2563EB', fill: 50 },
  'Under beredning': { label: 'Under beredning', tone: '#D97706', fill: 75 },
  Avvisad: { label: 'Avvisad', tone: '#DC2626', fill: 25 },
  Avslag: { label: 'Avslutad', tone: '#DC2626', fill: 100 },
  'Utreds ej': { label: 'Avslutad', tone: '#DC2626', fill: 100 },
  Genomförs: { label: 'Genomförs', tone: '#16A34A', fill: 100 },
  Genomfört: { label: 'Genomförs', tone: '#16A34A', fill: 100 },
  'För få röster': { label: 'För få röster', tone: '#DC2626', fill: 100 },
  Beslutad: { label: 'Beslutad', tone: '#9CA3AF', fill: 100 },
  'Ej längre listad': { label: 'Ej längre listad', tone: '#9CA3AF', fill: 100 },
}

const metaByLowercase = Object.fromEntries(
  Object.entries(STANDARDIZED_DECISION_META).map(([key, meta]) => [
    key.toLowerCase(),
    meta,
  ]),
) as Record<string, StandardizedDecisionMeta>

/** Lookup display metadata for a standardized_decision value. */
export function lookupStandardizedDecision(
  standardizedDecision: string | null | undefined,
): StandardizedDecisionMeta | null {
  const key = (standardizedDecision || '').trim()
  if (!key) return null
  return metaByLowercase[key.toLowerCase()] ?? null
}

/** Fallback when standardized_decision is set but not yet in the registry. */
export function fallbackDecisionMeta(
  standardizedDecision: string,
): StandardizedDecisionMeta {
  return {
    label: standardizedDecision,
    tone: '#9CA3AF',
    fill: 100,
  }
}
