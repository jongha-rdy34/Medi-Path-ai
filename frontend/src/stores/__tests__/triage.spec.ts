import { delay } from 'msw'
import { http, HttpResponse } from 'msw/http'
import { setupServer } from 'msw/node'
import { createPinia, setActivePinia } from 'pinia'
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import { createHandlers } from '../../mocks/handlers'
import examples from '../../mocks/examples.json'
import { useTriageStore } from '../triage'

const server = setupServer()

beforeAll(() => server.listen({ onUnhandledFrame: 'error' }))
beforeEach(() => {
  server.use(...createHandlers())
  setActivePinia(createPinia())
})
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

describe('triage store', () => {
  it('asks follow-up questions, then shows the result', async () => {
    const store = useTriageStore()

    await store.send('어제부터 열이 나요')
    expect(store.stage).toBe('chat')
    expect(store.questions.length).toBeGreaterThan(0)

    await store.send('설사도 해요')
    expect(store.stage).toBe('result')
    expect(store.result?.predictions).toHaveLength(3)
    expect(store.result?.emergency).toBe(false)
  })

  it('collects answers per question and sends them as one message', async () => {
    const sent: string[] = []
    server.events.on('request:start', async ({ request }) => {
      if (request.method === 'POST' && request.url.includes('/messages')) {
        sent.push(((await request.clone().json()) as { text: string }).text)
      }
    })
    const store = useTriageStore()
    await store.send('어제부터 열이 나요')
    const [q1, , q3] = store.questions

    store.toggleAnswer(q1!, '설사')
    store.toggleAnswer(q3!, '오한')
    store.toggleAnswer(q3!, '근육통')
    expect(store.answers).toEqual({ q1: ['설사'], q3: ['오한', '근육통'] })
    expect(sent).toHaveLength(1)

    await store.sendAnswers('')

    expect(sent[1]).toBe('설사나 구토가 있나요? → 설사 / 함께 있는 증상을 모두 골라 주세요. → 오한, 근육통')
    expect(store.stage).toBe('result')
    expect(store.answers).toEqual({})
    server.events.removeAllListeners()
  })

  it('shows the follow-up questions as cards, not as separate chat lines', async () => {
    const store = useTriageStore()

    await store.send('어제부터 열이 나요')

    expect(store.questions).toHaveLength(3)
    expect(store.chat.filter((l) => l.from === 'assistant')).toHaveLength(1)
  })

  it('goes straight to the hospitals of a picked department, without any triage call', async () => {
    const store = useTriageStore()

    store.pickDepartment('12')

    expect(store.stage).toBe('department')
    expect(store.department).toEqual({ code: '12', name: '안과' })
    expect(store.sessionId).toBeNull()
    expect(store.result).toBeNull()

    store.leaveDepartment()
    expect(store.stage).toBe('chat')
    expect(store.department).toBeNull()
  })

  it('shows the emergency notice as soon as it is detected', async () => {
    const store = useTriageStore()

    await store.send('가슴이 아프고 숨이 차요')

    expect(store.emergency).toBe(true)
    expect(store.emergencyNotice?.call_number).toBe('119')
    expect(store.result?.emergency).toBe(true)
  })

  it('keeps the typed text only in memory and clears it on reset', async () => {
    const store = useTriageStore()
    await store.send('어제부터 열이 나요')

    store.reset()

    expect(store.chat).toEqual([])
    expect(store.sessionId).toBeNull()
  })

  it('shows the first progress step right after sending', async () => {
    server.use(
      http.post('*/api/triage/sessions/:id/messages', async () => {
        await delay(50)
        return HttpResponse.json(examples.message.resultReady)
      }),
      http.get('*/api/triage/sessions/:id/result', () => HttpResponse.json(examples.result.normal)),
    )
    const store = useTriageStore()

    const pending = store.send('열이 나요')
    await Promise.resolve()
    expect(store.step).toBe('extract')
    await pending
    expect(store.step).toBe('done')
  })

  it('says the answer is slower than usual after 10 seconds, and clears it when done', async () => {
    let answer!: () => void
    const answered = new Promise<void>((resolve) => (answer = resolve))
    server.use(
      http.post('*/api/triage/sessions/:id/messages', async () => {
        await answered
        return HttpResponse.json(examples.message.resultReady)
      }),
      http.get('*/api/triage/sessions/:id/result', () => HttpResponse.json(examples.result.normal)),
    )
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      const store = useTriageStore()
      const pending = store.send('열이 나요')
      await vi.advanceTimersByTimeAsync(9_000)
      expect(store.slow).toBe(false)
      await vi.advanceTimersByTimeAsync(1_500)
      expect(store.slow).toBe(true)
      answer()
      await pending
      expect(store.slow).toBe(false)
    } finally {
      vi.useRealTimers()
    }
  })

  it('offers a retry when the service is temporarily unavailable', async () => {
    let calls = 0
    server.use(
      http.post('*/api/triage/sessions/:id/messages', () => {
        calls += 1
        if (calls === 1) {
          return HttpResponse.json(
            { code: 'llm_unavailable', message: '증상 분석이 잠시 어렵습니다. 잠시 후 다시 시도해 주세요.' },
            { status: 503 },
          )
        }
        return HttpResponse.json(examples.message.resultReady)
      }),
      http.get('*/api/triage/sessions/:id/result', () => HttpResponse.json(examples.result.normal)),
    )
    const store = useTriageStore()

    await store.send('열이 나요')
    expect(store.error).toContain('다시 시도')
    expect(store.canRetry).toBe(true)

    await store.retry()
    expect(store.error).toBeNull()
    expect(store.stage).toBe('result')
    expect(calls).toBe(2)
  })

  it('opens the realtime ER page from home and leaves it again (2026-12-21)', () => {
    const store = useTriageStore()

    store.openEmergencyRooms()
    expect(store.stage).toBe('emergency')

    store.leaveEmergencyRooms()
    expect(store.stage).toBe('chat')

    store.openEmergencyRooms()
    store.reset()
    expect(store.stage).toBe('chat')
  })
})
