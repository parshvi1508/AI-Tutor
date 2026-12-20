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
export type TutorMode = 'answer' | 'quiz' | 'summary' | 'step_by_step'
export interface QuizQuestion {
  question: string
  options: string[]
  correct_answer: string
  explanation: string
  page_references: number[]
}

export interface AnswerSummary {
  mode?: TutorMode
  citations?: Citation[]
  quiz_questions?: QuizQuestion[] | null
  summary?: string | null
  topic?: string | null
  prerequisites?: string[]
  steps?: string[]
  key_points?: string[]
  insufficient_evidence?: boolean
  retrieval_strategy?: string
  invalid_pages?: number[]
  retrieval_scores?: { chunk_id: string; rrf_score: number; semantic_score: number; keyword_score: number; cross_encoder_score: number }[]
  evidence?: { chunk_id: string; chapter: string | null; parent_heading: string | null; content: string; source_pages: number[]; low_ocr_pages: number[] }[]
  ocr_confidence_warnings?: string[]
  claim_verifications?: {
    claim: string
    status: 'supported' | 'contradictory' | 'insufficient' | 'unverified'
    method: 'semantic' | 'heuristic' | 'unavailable' | 'missing_page'
    evidence_text: string
    page_numbers: number[]
  }[]
  answer?: string
  explanation?: string[]
  example?: string | null
  follow_up_question?: string | null
  grounding_status?: 'supported' | 'partial' | 'insufficient'
}
