// Conversation state. The typed text lives only in memory for display and is
// never written to storage (SPEC section 6: raw symptoms are not stored).
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { api } from '../api/client'
import type { EmergencyNotice, FollowUpQuestion, TriageResult } from '../api/types'
import { type Answers, composeAnswers, toggleChoice } from './answers'
import { findDepartment } from './departments'
import type { DepartmentOption } from '../features/hospitals/departments'

export type Step = 'idle' | 'extract' | 'analyze' | 'done'

// After this long without an answer, the progress moves from 'extract' to 'analyze'.
const ANALYZE_AFTER_MS = 1500
// Symptom extraction may take up to 25 s on a slow Gemini (LLM_EXTRACT_BUDGET_S). After this,
// the progress shows a calm note so the wait does not look stuck.
const SLOW_AFTER_MS = 10_000
export const QUESTIONS_INTRO = '아래 질문에 답해 주시면 더 정확하게 안내해 드릴게요. 모르는 질문은 건너뛰어도 됩니다.'

export interface ChatLine {
  from: 'user' | 'assistant'
  text: string
}

export const useTriageStore = defineStore('triage', () => {
  const sessionId = ref<string | null>(null)
  const stage = ref<'chat' | 'result' | 'department' | 'emergency'>('chat')
  // Department picked directly (quick pick): hospitals only, no triage call.
  const department = ref<DepartmentOption | null>(null)
  const chat = ref<ChatLine[]>([])
  const questions = ref<FollowUpQuestion[]>([])
  // Picked choices per question_id, in memory only.
  const answers = ref<Answers>({})
  const emergency = ref(false)
  const emergencyNotice = ref<EmergencyNotice | null>(null)
  const result = ref<TriageResult | null>(null)
  const busy = ref(false)
  const error = ref<string | null>(null)
  const step = ref<Step>('idle')
  const slow = ref(false)
  // Last sent text, kept in memory only so a failed send can be retried.
  const lastText = ref<string | null>(null)
  const canRetry = computed(() => error.value !== null && lastText.value !== null)

  async function send(text: string, isRetry = false) {
    const trimmed = text.trim()
    if (!trimmed || busy.value) return
    busy.value = true
    error.value = null
    lastText.value = trimmed
    step.value = 'extract'
    const timer = setTimeout(() => {
      if (busy.value) step.value = 'analyze'
    }, ANALYZE_AFTER_MS)
    slow.value = false
    const slowTimer = setTimeout(() => {
      if (busy.value) slow.value = true
    }, SLOW_AFTER_MS)
    if (!isRetry) chat.value.push({ from: 'user', text: trimmed })
    try {
      if (!sessionId.value) sessionId.value = (await api.createSession()).session_id
      const res = await api.sendMessage(sessionId.value, trimmed)
      emergency.value = res.emergency
      emergencyNotice.value = res.emergency_notice
      if (res.status === 'needs_more_info') {
        questions.value = res.questions
        answers.value = {}
        chat.value.push({ from: 'assistant', text: QUESTIONS_INTRO })
      } else {
        questions.value = []
        answers.value = {}
        result.value = await api.getResult(res.result_url)
        stage.value = 'result'
      }
      step.value = 'done'
      lastText.value = null
    } catch (e) {
      error.value = e instanceof Error ? e.message : '요청을 처리하지 못했습니다.'
      step.value = 'idle'
    } finally {
      clearTimeout(timer)
      clearTimeout(slowTimer)
      slow.value = false
      busy.value = false
    }
  }

  function toggleAnswer(q: FollowUpQuestion, choice: string) {
    if (busy.value) return
    const next = toggleChoice(q, answers.value[q.question_id] ?? [], choice)
    const { [q.question_id]: _old, ...rest } = answers.value
    answers.value = next.length ? { ...rest, [q.question_id]: next } : rest
  }

  /** Sends the picked answers and the typed text as one message. */
  async function sendAnswers(typed: string) {
    await send(composeAnswers(questions.value, answers.value, typed))
  }

  async function retry() {
    if (lastText.value) await send(lastText.value, true)
  }

  function pickDepartment(code: string) {
    const picked = findDepartment(code)
    if (!picked || busy.value) return
    department.value = picked
    stage.value = 'department'
  }

  function leaveDepartment() {
    department.value = null
    stage.value = 'chat'
  }

  /** "실시간 응급실" on the first screen (2026-12-21): the nearby ERs without a symptom analysis. */
  function openEmergencyRooms() {
    if (busy.value) return
    stage.value = 'emergency'
  }

  function leaveEmergencyRooms() {
    stage.value = 'chat'
  }

  function reset() {
    sessionId.value = null
    stage.value = 'chat'
    department.value = null
    chat.value = []
    questions.value = []
    answers.value = {}
    emergency.value = false
    emergencyNotice.value = null
    result.value = null
    error.value = null
    step.value = 'idle'
    lastText.value = null
  }

  return {
    sessionId,
    stage,
    department,
    chat,
    questions,
    answers,
    emergency,
    emergencyNotice,
    result,
    busy,
    error,
    step,
    slow,
    canRetry,
    send,
    sendAnswers,
    toggleAnswer,
    retry,
    reset,
    pickDepartment,
    leaveDepartment,
    openEmergencyRooms,
    leaveEmergencyRooms,
  }
})
