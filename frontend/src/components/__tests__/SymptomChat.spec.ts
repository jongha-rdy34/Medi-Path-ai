import { flushPromises, mount } from '@vue/test-utils'
import { setupServer } from 'msw/node'
import { createPinia, setActivePinia } from 'pinia'
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import { createHandlers } from '../../mocks/handlers'
import SymptomChat from '../SymptomChat.vue'

const server = setupServer()
let sent: string[] = []

beforeAll(() => {
  server.listen({ onUnhandledFrame: 'error' })
  server.events.on('request:start', async ({ request }) => {
    if (request.method === 'POST' && request.url.includes('/messages')) {
      sent.push(((await request.clone().json()) as { text: string }).text)
    }
  })
})
beforeEach(() => {
  sent = []
  server.use(...createHandlers())
  setActivePinia(createPinia())
})
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

async function askFirst() {
  const wrapper = mount(SymptomChat, { attachTo: document.body })
  await wrapper.find('textarea').setValue('어제부터 열이 나요')
  await wrapper.find('form').trigger('submit')
  await vi.waitFor(() => expect(wrapper.findAll('[data-test="question"]').length).toBeGreaterThan(0))
  return wrapper
}

const cards = (w: Awaited<ReturnType<typeof askFirst>>) => w.findAll('[data-test="question"]')
const chip = (w: Awaited<ReturnType<typeof askFirst>>, card: number, label: string) =>
  cards(w)[card]!.findAll('button').find((b) => b.text() === label)!

describe('SymptomChat follow-up questions', () => {
  it('shows each question with only its own choices', async () => {
    const w = await askFirst()

    expect(cards(w)).toHaveLength(3)
    expect(cards(w)[0]!.find('legend').text()).toBe('설사나 구토가 있나요?')
    expect(cards(w)[0]!.findAll('button').map((b) => b.text())).toEqual(['설사', '구토', '둘 다', '없음', '잘 모르겠어요'])
    expect(cards(w)[1]!.findAll('button').map((b) => b.text())).toContain('배꼽 주위')
    expect(cards(w)[2]!.text()).toContain('여러 개 고를 수 있어요')
    w.unmount()
  })

  it('toggles a choice without sending it', async () => {
    const w = await askFirst()

    await chip(w, 0, '설사').trigger('click')
    expect(chip(w, 0, '설사').attributes('aria-pressed')).toBe('true')
    await chip(w, 0, '구토').trigger('click')
    expect(chip(w, 0, '설사').attributes('aria-pressed')).toBe('false')
    expect(chip(w, 0, '구토').attributes('aria-pressed')).toBe('true')
    await chip(w, 0, '구토').trigger('click')
    expect(chip(w, 0, '구토').attributes('aria-pressed')).toBe('false')

    await flushPromises()
    expect(sent).toHaveLength(1)
    w.unmount()
  })

  it('allows several choices on a multi question', async () => {
    const w = await askFirst()

    await chip(w, 2, '오한').trigger('click')
    await chip(w, 2, '근육통').trigger('click')

    expect(chip(w, 2, '오한').attributes('aria-pressed')).toBe('true')
    expect(chip(w, 2, '근육통').attributes('aria-pressed')).toBe('true')
    w.unmount()
  })

  it('sends the answered questions and the typed text at once with "답변 보내기"', async () => {
    const w = await askFirst()
    await chip(w, 1, '윗배').trigger('click')
    await w.find('textarea').setValue('밥 먹고 나면 더 아파요')

    const submit = w.find('form button[type="submit"]')
    expect(submit.text()).toBe('답변 보내기')
    await w.find('form').trigger('submit')
    await vi.waitFor(() => expect(cards(w)).toHaveLength(0))

    expect(sent).toEqual(['어제부터 열이 나요', '배의 어느 쪽이 가장 아픈가요? → 윗배 / 밥 먹고 나면 더 아파요'])
    expect(cards(w)).toHaveLength(0)
    w.unmount()
  })

  it('can send without answering any question', async () => {
    const w = await askFirst()

    const submit = w.find('form button[type="submit"]')
    expect(submit.attributes('disabled')).toBeUndefined()
    await w.find('form').trigger('submit')
    await vi.waitFor(() => expect(sent).toHaveLength(2))

    expect(sent[1]).toBe('잘 모르겠어요')
    w.unmount()
  })

  it('has "잘 모르겠어요" on every card and sends it as the answer of that question', async () => {
    const w = await askFirst()
    for (const card of cards(w)) {
      expect(card.findAll('button').filter((b) => b.text() === '잘 모르겠어요')).toHaveLength(1)
    }

    await chip(w, 2, '오한').trigger('click')
    await chip(w, 2, '잘 모르겠어요').trigger('click')
    expect(chip(w, 2, '오한').attributes('aria-pressed')).toBe('false')
    await chip(w, 0, '잘 모르겠어요').trigger('click')
    await w.find('form').trigger('submit')
    await vi.waitFor(() => expect(sent).toHaveLength(2))

    expect(sent[1]).toBe(
      '설사나 구토가 있나요? → 잘 모르겠어요 / 함께 있는 증상을 모두 골라 주세요. → 잘 모르겠어요',
    )
    w.unmount()
  })
})

// 2026-12-19 release: before typing, the user sees where the text goes and what to do in an emergency.
describe('start notices', () => {
  it('shows the privacy notice and a 119 call link before the first message', () => {
    const w = mount(SymptomChat)
    const notices = w.find('[data-test="start-notices"]')
    expect(notices.text()).toContain('Google Gemini')
    expect(notices.text()).toContain('원문은 저장하지 않습니다')
    expect(notices.text()).toContain('이름·연락처·주소')
    expect(notices.find('a[href="tel:119"]').exists()).toBe(true)
  })

  it('adds a symptom chip to the text box', async () => {
    const w = mount(SymptomChat)
    const chip = (label: string) => w.findAll('[data-test="symptom-chip"]').find((b) => b.text().includes(label))!
    await chip('열').trigger('click')
    await chip('기침').trigger('click')
    expect((w.find('textarea').element as HTMLTextAreaElement).value).toBe('열, 기침')
  })

  it('offers only symptoms the model knows (no 치통)', () => {
    const w = mount(SymptomChat)
    const labels = w.findAll('[data-test="symptom-chip"]').map((b) => b.text())
    expect(labels).toContain('+ 콧물')
    expect(labels.some((l) => l.includes('치통'))).toBe(false)
  })

  it('hides them once the conversation started', async () => {
    const w = await askFirst()
    expect(w.find('[data-test="start-notices"]').exists()).toBe(false)
  })
})
