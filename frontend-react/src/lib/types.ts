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

export type DocumentState = 'pending' | 'processing' | 'completed' | 'failed'

export interface Textbook {
  document_id: string
  filename: string
  status: DocumentState
  total_pages: number | null
  created_at: string
}

export interface DocumentStatus {
  document_id: string
  status: DocumentState
  total_pages: number | null
  chunks_count: number
  low_confidence_pages: number
  error_message: string | null
  created_at: string
}

export interface UploadResult {
  document_id: string
  status: string
}

export interface Heading {
  block_id: string
  title: string
  page_number: number
}

export interface Citation {
  chunk_id: string
  page_numbers: number[]
  relevant_text: string
  confidence: number
}

export interface TranscriptionResult {
  text: string
  language: string
  confidence: number
  duration_seconds: number
}

/** Payload of the stream's closing `done` event. */
export interface AnswerSummary {
  answer?: string
  explanation?: string[]
  example?: string | null
  follow_up_question?: string | null
  grounding_status?: 'supported' | 'partial' | 'insufficient'
}
