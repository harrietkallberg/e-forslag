/**
 * Closed national Status set (CONTEXT.md, ADR 0005).
 * Visitor chips exist only for the six visible values.
 */
export type StandardizedDecisionMeta = {
  /** Label shown on cards and Förslagsdetalj */
  label: string
  /** Chip color */
  tone: string
}

const VISITOR_STATUS_CHIP: Record<string, StandardizedDecisionMeta> = {
  'Röstning pågår': { label: 'Röstning pågår', tone: '#2563EB' },
  'Utredning pågår': { label: 'Utredning pågår', tone: '#D97706' },
  'Beslut fattat': { label: 'Beslut fattat', tone: '#7DD3FC' },
  Genomförs: { label: 'Genomförs', tone: '#16A34A' },
  'Genomförs ej': { label: 'Genomförs ej', tone: '#DC2626' },
  'Utreds ej, för få röster': {
    label: 'Utreds ej, för få röster',
    tone: '#9CA3AF',
  },
}

const OMITTED_FROM_VISITOR = new Set([
  'Avvisat utan publicering',
  'Ej längre listad',
])

/**
 * Old persisted Status → canonical visitor Status (CONTEXT.md).
 * Chips always show the national label, not the former name.
 */
const LEGACY_TO_CANONICAL: Record<string, string> = {
  inkommen: 'Röstning pågår',
  'under beredning': 'Utredning pågår',
  beslutad: 'Beslut fattat',
  genomfört: 'Genomförs',
  avslag: 'Genomförs ej',
  avvisad: 'Genomförs ej',
  'utreds ej': 'Utreds ej, för få röster',
  'för få röster': 'Utreds ej, för få röster',
}

/** Canonical keys match decision_mappings.standardized_decision values exactly. */

const metaByLowercase = Object.fromEntries(
  Object.entries(VISITOR_STATUS_CHIP).map(([key, meta]) => [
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
  if (OMITTED_FROM_VISITOR.has(key)) return null
  const canonical = LEGACY_TO_CANONICAL[key.toLowerCase()] ?? key
  return metaByLowercase[canonical.toLowerCase()] ?? null
}

export function isOmittedFromVisitor(
  standardizedDecision: string | null | undefined,
): boolean {
  return OMITTED_FROM_VISITOR.has((standardizedDecision || '').trim())
}
