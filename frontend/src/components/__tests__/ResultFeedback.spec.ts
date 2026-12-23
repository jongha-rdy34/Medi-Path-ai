import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { api } from '../../api/client'
import ResultFeedback from '../ResultFeedback.vue'

const SID = '3f1c2b7e-8a4d-4c6e-9b1a-2d5e7f9a0c11'
const PLACEHOLDER = '앱 사용 의견을 적어 주세요(증상·개인정보는 적지 마세요)'
const CONSENT = '입력하신 문장을 서비스 개선에 사용해도 될까요? (개인정보는 자동으로 가려집니다)'

afterEach(() => vi.restoreAllMocks())

function setup() {
  return mount(ResultFeedback, { props: { sessionId: SID } })
}

describe('ResultFeedback', () => {
  it('asks 1-5, optional visited department and opinion with the agreed placeholder', () => {
    const w = setup()

    expect(w.text()).toContain('도움이 됐나요?')
    const ratings = w.findAll('[data-test="rating"]')
    expect(ratings.map((b) => b.text().trim())).toEqual(['1', '2', '3', '4', '5'])
    expect(ratings[0]!.attributes('aria-label')).toBe('1점 전혀 아니에요')
    expect(ratings[4]!.attributes('aria-label')).toBe('5점 아주 도움이 됐어요')
    // v1.1.1: the direction of the scale is spelled out with its numbers.
    expect(w.find('[data-test="scale"]').text()).toMatch(/1\s*전혀 아니에요.*5\s*아주 도움이 됐어요/)
    expect(w.find('select[data-test="visited"] option[value="01"]').text()).toBe('내과')
    expect(w.find('select[data-test="visited"] option[value="24"]').exists()).toBe(false)
    const opinion = w.find('textarea[data-test="opinion"]')
    expect(opinion.attributes('placeholder')).toBe(PLACEHOLDER)
    expect(opinion.attributes('maxlength')).toBe('500')
    expect(w.find('[data-test="feedback-submit"]').attributes('disabled')).toBeDefined()
    expect(w.text()).not.toContain(CONSENT)
  })

  it('sends the rating with only the fields the user filled and thanks them', async () => {
    const send = vi.spyOn(api, 'sendFeedback').mockResolvedValue({ saved: true, ask_consent: false })
    const w = setup()

    await w.findAll('[data-test="rating"]')[4]!.trigger('click')
    await w.find('[data-test="feedback-submit"]').trigger('click')
    await flushPromises()

    expect(send).toHaveBeenCalledWith(SID, { rating: 5 })
    expect(w.find('[data-test="feedback-thanks"]').exists()).toBe(true)
    expect(w.text()).not.toContain(CONSENT)
  })

  it('asks for consent after a not-helpful rating and sends the answer', async () => {
    const send = vi.spyOn(api, 'sendFeedback').mockResolvedValue({ saved: true, ask_consent: true })
    const consent = vi.spyOn(api, 'sendConsent').mockResolvedValue({ saved: true })
    const w = setup()

    await w.findAll('[data-test="rating"]')[1]!.trigger('click')
    await w.find('select[data-test="visited"]').setValue('05')
    await w.find('textarea[data-test="opinion"]').setValue('  글씨가 작아요 ')
    await w.find('[data-test="feedback-submit"]').trigger('click')
    await flushPromises()

    expect(send).toHaveBeenCalledWith(SID, { rating: 2, visited_department_code: '05', opinion: '글씨가 작아요' })
    expect(w.find('[data-test="consent"]').text()).toContain(CONSENT)
    const buttons = w.findAll('[data-test="consent"] button').map((b) => b.text())
    expect(buttons).toEqual(['허용', '아니요'])

    await w.findAll('[data-test="consent"] button')[0]!.trigger('click')
    await flushPromises()

    expect(consent).toHaveBeenCalledWith(SID, true)
    expect(w.find('[data-test="consent"]').exists()).toBe(false)
    expect(w.find('[data-test="feedback-thanks"]').exists()).toBe(true)
  })

  it('"아니요" sends allow=false', async () => {
    vi.spyOn(api, 'sendFeedback').mockResolvedValue({ saved: true, ask_consent: true })
    const consent = vi.spyOn(api, 'sendConsent').mockResolvedValue({ saved: false })
    const w = setup()

    await w.findAll('[data-test="rating"]')[0]!.trigger('click')
    await w.find('[data-test="feedback-submit"]').trigger('click')
    await flushPromises()
    await w.findAll('[data-test="consent"] button')[1]!.trigger('click')
    await flushPromises()

    expect(consent).toHaveBeenCalledWith(SID, false)
  })

  it('keeps the form and shows a retry message when sending fails', async () => {
    vi.spyOn(api, 'sendFeedback').mockRejectedValue(new Error('network'))
    const w = setup()

    await w.findAll('[data-test="rating"]')[3]!.trigger('click')
    await w.find('[data-test="feedback-submit"]').trigger('click')
    await flushPromises()

    expect(w.find('[data-test="feedback-error"]').exists()).toBe(true)
    expect(w.find('[data-test="feedback-submit"]').exists()).toBe(true)
  })
})
