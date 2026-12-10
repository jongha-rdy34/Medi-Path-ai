import { describe, expect, it } from 'vitest'

import type { FollowUpQuestion } from '../../api/types'
import { composeAnswers, MAX_MESSAGE, toggleChoice } from '../answers'

const QUESTIONS: FollowUpQuestion[] = [
  { question_id: 'q1', text: '두통은 언제 시작됐나요?', choices: ['오늘 시작됨', '2~3일 됨'] },
  { question_id: 'q2', text: '통증은 어느 정도인가요?', choices: ['참을 만한 정도', '매우 심함'] },
  {
    question_id: 'q3',
    text: '함께 있는 증상을 모두 골라 주세요.',
    choices: ['기침', '콧물', '오한', '없음'],
    multi: true,
  },
]

describe('toggleChoice', () => {
  const single = QUESTIONS[0]!
  const multi = QUESTIONS[2]!

  it('picks one choice for a single question and replaces the previous one', () => {
    expect(toggleChoice(single, [], '오늘 시작됨')).toEqual(['오늘 시작됨'])
    expect(toggleChoice(single, ['오늘 시작됨'], '2~3일 됨')).toEqual(['2~3일 됨'])
  })

  it('clears the choice when it is pressed again', () => {
    expect(toggleChoice(single, ['오늘 시작됨'], '오늘 시작됨')).toEqual([])
    expect(toggleChoice(multi, ['기침', '오한'], '기침')).toEqual(['오한'])
  })

  it('adds choices for a multi question in the order of the choices', () => {
    expect(toggleChoice(multi, ['오한'], '기침')).toEqual(['기침', '오한'])
  })

  it('treats "없음" as exclusive in a multi question', () => {
    expect(toggleChoice(multi, ['기침', '오한'], '없음')).toEqual(['없음'])
    expect(toggleChoice(multi, ['없음'], '콧물')).toEqual(['콧물'])
  })
})

describe('composeAnswers', () => {
  it('pairs each answered question with its answer', () => {
    const text = composeAnswers(QUESTIONS, { q1: ['2~3일 됨'], q2: ['매우 심함'], q3: ['기침', '오한'] }, '')

    expect(text).toBe(
      '두통은 언제 시작됐나요? → 2~3일 됨 / 통증은 어느 정도인가요? → 매우 심함 / ' +
        '함께 있는 증상을 모두 골라 주세요. → 기침, 오한',
    )
  })

  it('leaves unanswered questions out', () => {
    expect(composeAnswers(QUESTIONS, { q2: ['참을 만한 정도'] }, '')).toBe(
      '통증은 어느 정도인가요? → 참을 만한 정도',
    )
  })

  it('adds the typed text after the answers', () => {
    expect(composeAnswers(QUESTIONS, { q1: ['오늘 시작됨'] }, '  목도 따가워요 ')).toBe(
      '두통은 언제 시작됐나요? → 오늘 시작됨 / 목도 따가워요',
    )
    expect(composeAnswers(QUESTIONS, {}, '목도 따가워요')).toBe('목도 따가워요')
  })

  it('says "잘 모르겠어요" when nothing was answered or typed', () => {
    expect(composeAnswers(QUESTIONS, {}, '   ')).toBe('잘 모르겠어요')
  })

  it('never exceeds the message limit of the contract', () => {
    const text = composeAnswers(QUESTIONS, { q1: ['오늘 시작됨'] }, '가'.repeat(600))

    expect(text.length).toBe(MAX_MESSAGE)
    expect(text.startsWith('두통은 언제 시작됐나요? → 오늘 시작됨 / 가')).toBe(true)
  })
})
