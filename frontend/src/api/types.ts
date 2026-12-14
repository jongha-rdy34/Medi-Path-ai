// Types for contracts/openapi.yaml (triage endpoints). Hospital types belong to
// src/features/hospitals/ (@ley-21, T21) and are not declared here.

export interface SymptomObservation {
  symptom_id: string
  severity?: 'mild' | 'moderate' | 'severe'
  duration_days?: number
}

export interface StructuredSymptoms {
  symptoms: SymptomObservation[]
}

export interface EmergencyNotice {
  reasons: string[]
  message: string
  call_number: '119'
}

export interface Session {
  session_id: string
  status: 'collecting' | 'result_ready'
  created_at: string
}

export interface FollowUpQuestion {
  question_id: string
  text: string
  choices?: string[]
  /** 0.5.0: several choices may be picked together (e.g. accompanying symptoms). */
  multi?: boolean
}

interface MessageBase {
  session_id: string
  structured_symptoms: StructuredSymptoms
  emergency: boolean
  emergency_notice: EmergencyNotice | null
}

export type MessageResponse =
  | (MessageBase & { status: 'needs_more_info'; questions: FollowUpQuestion[] })
  | (MessageBase & { status: 'result_ready'; result_url: string })

export type Likelihood = 'high' | 'medium' | 'low'

export interface TriageResult {
  session_id: string
  emergency: boolean
  emergency_notice: EmergencyNotice | null
  /**
   * Screen order. `probability` is for evaluation only and is never shown; the screen shows
   * `likelihood` (contract 0.4.0). `note`: only for a disease rare in Korea (0.3.0).
   */
  predictions: {
    disease_id: string
    disease_name_ko: string
    probability: number
    likelihood?: Likelihood
    note?: string
  }[]
  /** true only when diseases rare in Korea changed the on-screen order (0.4.0). */
  order_adjusted?: boolean
  recommended_departments: { code: string; name_ko: string; reason: string }[]
  explanation: string
  structured_symptoms: StructuredSymptoms
  disclaimer: string
  model_version: string
  created_at: string
}

export interface ApiError {
  code: string
  message: string
}

/** 0.6.0: result feedback (POST /api/triage/sessions/{id}/feedback). */
export interface FeedbackRequest {
  rating: 1 | 2 | 3 | 4 | 5
  visited_department_code?: string
  opinion?: string
}

export interface FeedbackResponse {
  saved: boolean
  ask_consent: boolean
}

export interface ConsentResponse {
  saved: boolean
}
