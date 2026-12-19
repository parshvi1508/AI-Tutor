export interface User {
  user_id: string
  email: string
  role: string
  institution_id: string | null
  created_at: string
}

export interface AuthTokens {
  access_token: string
  refresh_token: string
  user_id: string
}

export interface Document {
  document_id: string
  filename: string
  status: string
  total_pages: number | null
  created_at: string
}

export interface DocumentStatus {
  document_id: string
  status: string
  total_pages: number | null
  chunks_count: number
  low_confidence_pages: number
  error_message: string | null
  created_at: string
}

export interface Citation {
  chunk_id: string
  page_numbers: number[]
  relevant_text: string
  confidence: number
}

export interface QueryResponse {
  answer: string
  explanation: string[]
  example: string | null
  citations: Citation[]
  grounding_status: string
  follow_up_question: string | null
  insufficient_evidence: boolean
  tokens_used: { prompt: number; completion: number }
  retrieval_scores: { chunk_id: string; rrf_score: number }[]
}

export interface SSEEvent {
  event: string
  data: Record<string, unknown>
}

export interface TranscriptionResult {
  text: string
  language: string
  confidence: number
  duration_seconds: number
}
