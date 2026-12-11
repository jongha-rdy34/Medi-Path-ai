// Follow-up answers: several questions are answered on screen and sent as one message.
// The text pairs each answered question with its answer ("질문 → 답 / 질문 → 답"), so a bare "예"
// or "아니오" still tells the symptom extractor what it is about, and the arrow keeps a symptom that
// is only named in the question ("설사나 구토가 있나요? → 설사") from being picked up. Unanswered
// questions are left out; "질문 모름" was no better (docs/perf/multi-answer-format.md, 2026-12-10).
import type { FollowUpQuestion } from '../api/types'

/** contracts/openapi.yaml MessageRequest.text maxLength */
export const MAX_MESSAGE = 500
export const NOTHING_ANSWERED = '잘 모르겠어요'
/** Added to every card (2026-12-11 team decision); sent as "질문 → 잘 모르겠어요". */
export const DONT_KNOW = '잘 모르겠어요'
const SEPARATOR = ' / '
// In a multi question, picking one of these clears the others (and the other way round).
const EXCLUSIVE = new Set(['없음', '모름', '아니오', '해당 없음', DONT_KNOW])
// LLM choices that mean the same as DONT_KNOW ("모름", "잘 모르겠음", ...): merged into it.
const SAME_AS_DONT_KNOW = /^(잘)?모(름|르겠(어요|음|다|습니다)?)$/

function isDontKnow(choice: string): boolean {
  return SAME_AS_DONT_KNOW.test(choice.replace(/\s+/g, ''))
}

/** The chips of a card: the LLM's choices without its "모름"-like ones, then "잘 모르겠어요". */
export function cardChoices(q: FollowUpQuestion): string[] {
  return [...(q.choices ?? []).filter((c) => !isDontKnow(c)), DONT_KNOW]
}

export type Answers = Record<string, string[]>

export function toggleChoice(q: FollowUpQuestion, picked: string[], choice: string): string[] {
  if (picked.includes(choice)) return picked.filter((c) => c !== choice)
  if (!q.multi) return [choice]
  const next = EXCLUSIVE.has(choice) ? [choice] : [...picked.filter((c) => !EXCLUSIVE.has(c)), choice]
  const order = cardChoices(q)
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
