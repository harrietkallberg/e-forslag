/** An Ansluten kommun, as the Kommun filter lists it. */
export type Kommun = {
  safe_name: string
  proper_name: string
}

/** One search result, as `GET /api/proposals/search` returns it. */
export type Proposal = {
  id: string
  title: string
  /** Kommun name as visitors read it. */
  municipality_name: string
  standardized_decision?: string | null
  /** What the Kommun decided (ADR 0015); only beside Beslut fattat. */
  utfall?: string | null
  voting_active: boolean
  /** Röstlänk: public vote URL on the Kommun's system. Null when there is none. */
  rostlank?: string | null
}
