/**
 * Closed national Status and Utfall sets (CONTEXT.md, ADR 0005 as amended by
 * ADR 0015). A Förslag shows one chip: its Utfall when the Kommun stated one,
 * otherwise its Status. Status chips exist only for the four visible values.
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
  'Utreds ej, för få röster': {
    label: 'Utreds ej, för få röster',
    tone: '#9CA3AF',
  },
}

/**
 * What the Kommun decided (ADR 0015). Genomförs and Genomförs ej keep the
 * green and red they had as Statusar, so visitors see today's colours for
 * today's outcomes; the two new values sit between them — light green, and a
 * yellow kept clear of Utredning pågår's orange.
 */
const VISITOR_UTFALL_CHIP: Record<string, StandardizedDecisionMeta> = {
  Genomförs: { label: 'Genomförs', tone: '#16A34A' },
  'Genomförs delvis': { label: 'Genomförs delvis', tone: '#86EFAC' },
  'Tas med i framtida planering': {
    label: 'Tas med i framtida planering',
    tone: '#FACC15',
  },
  'Genomförs ej': { label: 'Genomförs ej', tone: '#DC2626' },
}

const OMITTED_FROM_VISITOR = new Set([
  'Avvisat utan publicering',
  'Ej längre listad',
])

/**
 * Old persisted Status → canonical visitor Status (CONTEXT.md).
 * Chips always show the national label, not the former name.
 *
 * The old labels that named an outcome (Genomfört, Avslag, Avvisad) are not
 * here: an outcome is an Utfall now, and reading one out of a label the
 * database no longer holds would be inferring what the Kommun did not state.
 */
const LEGACY_TO_CANONICAL: Record<string, string> = {
  inkommen: 'Röstning pågår',
  'under beredning': 'Utredning pågår',
  beslutad: 'Beslut fattat',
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

/**
 * Lookup display metadata for a decision_mappings.utfall value. Case-sensitive,
 * with no legacy spellings to forgive: the set is closed and only ever written
 * through the database's CHECK. Surrounding whitespace is ignored, as it is for
 * Status.
 */
export function lookupUtfall(
  utfall: string | null | undefined,
): StandardizedDecisionMeta | null {
  return VISITOR_UTFALL_CHIP[(utfall || '').trim()] ?? null
}

export function isOmittedFromVisitor(
  standardizedDecision: string | null | undefined,
): boolean {
  return OMITTED_FROM_VISITOR.has((standardizedDecision || '').trim())
}
