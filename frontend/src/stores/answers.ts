// Follow-up answers: several questions are answered on screen and sent as one message.
// The text pairs each answered question with its answer ("질문 → 답 / 질문 → 답"), so a bare "예"
// or "아니오" still tells the symptom extractor what it is about, and the arrow keeps a symptom that
// is only named in the question ("설사나 구토가 있나요? → 설사") from being picked up. Unanswered
// questions are left out; "질문 모름" was no better (docs/perf/multi-answer-format.md, 2026-12-10).
import type { FollowUpQuestion } from '../api/types'

/** contracts/openapi.yaml MessageRequest.text maxLength */
export const MAX_MESSAGE = 500
export const NOTHING_ANSWERED = '잘 모르겠어요'
const SEPARATOR = ' / '
// In a multi question, picking one of these clears the others (and the other way round).
const EXCLUSIVE = new Set(['없음', '모름', '아니오', '해당 없음'])

export type Answers = Record<string, string[]>

export function toggleChoice(q: FollowUpQuestion, picked: string[], choice: string): string[] {
  if (picked.includes(choice)) return picked.filter((c) => c !== choice)
  if (!q.multi) return [choice]
  const next = EXCLUSIVE.has(choice) ? [choice] : [...picked.filter((c) => !EXCLUSIVE.has(c)), choice]
  const order = q.choices ?? []
  return next.sort((a, b) => order.indexOf(a) - order.indexOf(b))
}

export function answersText(questions: FollowUpQuestion[], answers: Answers): string {
  return questions
    .filter((q) => answers[q.question_id]?.length)
    .map((q) => `${q.text} → ${answers[q.question_id]!.join(', ')}`)
    .join(SEPARATOR)
}

export function composeAnswers(questions: FollowUpQuestion[], answers: Answers, typed: string): string {
  const parts = [answersText(questions, answers), typed.trim()].filter(Boolean)
  return parts.length ? parts.join(SEPARATOR).slice(0, MAX_MESSAGE) : NOTHING_ANSWERED
}
