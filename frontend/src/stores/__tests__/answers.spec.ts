import { describe, expect, it } from 'vitest'

import type { FollowUpQuestion } from '../../api/types'
import { cardChoices, composeAnswers, DONT_KNOW, MAX_MESSAGE, toggleChoice } from '../answers'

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

describe('"잘 모르겠어요" on every card (2026-12-11)', () => {
  it('is added at the end of every question, also one without choices', () => {
    expect(DONT_KNOW).toBe('잘 모르겠어요')
    expect(cardChoices(QUESTIONS[0]!)).toEqual(['오늘 시작됨', '2~3일 됨', '잘 모르겠어요'])
    expect(cardChoices({ question_id: 'q9', text: '어디가 아프세요?', choices: [] })).toEqual([
      '잘 모르겠어요',
    ])
    expect(cardChoices({ question_id: 'q9', text: '어디가 아프세요?' })).toEqual(['잘 모르겠어요'])
  })

  it('merges a similar choice the LLM already gave instead of showing it twice', () => {
    for (const similar of ['모름', '모르겠어요', '잘 모름', '잘 모르겠음', '잘 모르겠어요', '잘모르겠어요']) {
      const q = { question_id: 'q1', text: '열이 있나요?', choices: ['예', similar, '아니오'] }
      expect(cardChoices(q)).toEqual(['예', '아니오', '잘 모르겠어요'])
    }
  })

  it('clears the other picks of that question, in single and multi questions', () => {
    const multi = QUESTIONS[2]!
    expect(toggleChoice(multi, ['기침', '오한'], DONT_KNOW)).toEqual([DONT_KNOW])
    expect(toggleChoice(multi, [DONT_KNOW], '콧물')).toEqual(['콧물'])
    expect(toggleChoice(QUESTIONS[0]!, ['오늘 시작됨'], DONT_KNOW)).toEqual([DONT_KNOW])
  })

  it('keeps the card order when "잘 모르겠어요" comes from a merged LLM choice', () => {
    const q = { question_id: 'q1', text: '함께 있는 증상', choices: ['모름', '기침', '콧물'], multi: true }
    expect(toggleChoice(q, ['콧물'], '기침')).toEqual(['기침', '콧물'])
  })

  it('is sent as "질문 → 잘 모르겠어요"', () => {
    expect(composeAnswers(QUESTIONS, { q1: [DONT_KNOW], q2: ['매우 심함'] }, '')).toBe(
      '두통은 언제 시작됐나요? → 잘 모르겠어요 / 통증은 어느 정도인가요? → 매우 심함',
    )
  })
})
