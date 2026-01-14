export type Proposal = {
  matter_id: string
  title: string
  summary?: string
  description?: string
  municipality: string
  end_date?: string
  votes: number
  status: string
  raw_decision?: string
  standardized_decision?: string | null
  voting_active: boolean 
  progress_num?: number
}

export type SwipeDirection = 'left' | 'right'

export type LikedProposal = {
  id: string
  user_id: string
  proposal_id: string
  municipality: string
}

export type UserProposal = {
  id: string
  user_id: string
  title: string
  summary: string
  municipality: string
  updated_at: string
}