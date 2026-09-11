// types.ts
// types.ts
export type Municipality = {
  municipality_code: number
  safe_name: string     // Required
  proper_name: string   // Required
  url?: string | null
}

export type ProposalFile = {
  name: string
  url: string
}

export type Proposal = {
  id: string
  municipality_safe_name: string // Updated to match your context/DB logic
  matter_id: string
  title: string
  summary?: string
  description?: string
  end_date?: string
  votes: number
  raw_decision?: string
  standardized_decision?: string | null
  /** What the Kommun decided (ADR 0015); only beside Status Beslut fattat. */
  utfall?: string | null
  voting_active: boolean
  /** What the Förslag is about (trafik, skola, …). Optional — omit in UI when null/absent. */
  amne?: string | null
  /** Public vote URL on the Kommun's system (readable matter page). */
  rostlank?: string | null
  /** Bifogade filer — attachments mirrored into Supabase Storage. Empty/absent when none. */
  files?: ProposalFile[]
}

export type MunicipalityMapData = {
  municipality_code: number
  safe_name: string
  proper_name: string
  in_system: boolean
  path: string | null
  /** Public leave-proposal URL on the Kommun's system (not a scrape feed). */
  lamnalank?: string | null
}