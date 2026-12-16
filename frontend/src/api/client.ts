import type {
  ApiError,
  ConsentResponse,
  FeedbackRequest,
  FeedbackResponse,
  MessageResponse,
  Session,
  TriageResult,
} from './types'

const BASE = import.meta.env.VITE_API_BASE_URL ?? ''

export class ApiRequestError extends Error {
  constructor(
    public status: number,
    public body: ApiError,
  ) {
    super(body.message)
  }
}

// Shown instead of the raw browser error ("Failed to fetch", "Unexpected end of JSON input") when
// the connection drops or the proxy answers without a JSON body (2026-12-16 production check).
export const CONNECTION_MESSAGE = '서버와 연결이 잠시 원활하지 않습니다. 잠시 후 다시 시도해 주세요.'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...init?.headers },
    })
  } catch {
    throw new ApiRequestError(0, { code: 'network_error', message: CONNECTION_MESSAGE })
  }
  let body: unknown
  try {
    body = await res.json()
  } catch {
    throw new ApiRequestError(res.status, { code: 'bad_response', message: CONNECTION_MESSAGE })
  }
  if (!res.ok) throw new ApiRequestError(res.status, body as ApiError)
  return body as T
}

export const api = {
  createSession: () => request<Session>('/api/triage/sessions', { method: 'POST' }),
  sendMessage: (sessionId: string, text: string) =>
    request<MessageResponse>(`/api/triage/sessions/${sessionId}/messages`, {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  getResult: (resultUrl: string) => request<TriageResult>(resultUrl),
  sendFeedback: (sessionId: string, body: FeedbackRequest) =>
    request<FeedbackResponse>(`/api/triage/sessions/${sessionId}/feedback`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  sendConsent: (sessionId: string, allow: boolean) =>
    request<ConsentResponse>(`/api/triage/sessions/${sessionId}/consent`, {
      method: 'POST',
      body: JSON.stringify({ allow }),
    }),
}
