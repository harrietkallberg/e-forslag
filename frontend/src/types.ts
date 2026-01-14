export type Proposal = {
  matter_id: string
  title: string
  summary?: string
  municipality: string
  created_at: string
  end_date?: string
  votes: number
  status: string
  decision?: string
  voting_active: boolean | number
  proposal_active: boolean
  progress_num?: number
}

export type SwipeDirection = 'left' | 'right'

export type LikedProposal = {
  id: string
  user_id: string
  proposal_id: string
  municipality: string
  created_at: string
}

export type UserProposal = {
  id: string
  user_id: string
  title: string
  summary: string
  municipality: string
  status: string
  created_at: string
  updated_at: string
}