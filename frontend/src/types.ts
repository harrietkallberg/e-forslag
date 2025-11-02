
export type Proposal = {
  matter_id: string
  title: string
  summary?: string
  municipality: string
  created_at: string
  votes: number
  status: string
  decision?: string
  voting_active: boolean
  proposal_active: boolean
}