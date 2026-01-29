// types.ts
// types.ts
export type Municipality = {
  municipality_code: number
  safe_name: string     // Required
  proper_name: string   // Required
  url?: string | null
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
  voting_active: boolean
  progress_num?: number
}

export type MunicipalityMapData = {
  municipality_code: number
  safe_name: string 
  proper_name: string 
  in_system: boolean
  path: string | null
}

export type SwipeDirection = 'left' | 'right'

export type LikedProposal = {
  id: string
  user_id: string
  proposal_id: string
  municipality_safe_name: string
}

export type UserProposal = {
  id: string
  user_id: string
  title: string
  summary: string
  municipality_safe_name: string
  updated_at: string
}