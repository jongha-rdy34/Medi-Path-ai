import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { TriageResult } from '../../api/types'
import examples from '../../mocks/examples.json'
import CautionBanner from '../CautionBanner.vue'
import ResultView from '../ResultView.vue'

const caution = examples.result.caution as TriageResult
const normal = examples.result.normal as TriageResult
const emergency = examples.result.emergency as TriageResult

describe('CautionBanner (contract 0.11.0)', () => {
  it('shows the title, message, each reason with its advice, and guidance steps', () => {
    const notice = {
      ...caution.caution_notice!,
      guidance: [{ key: 'burn_severity' as const, title: '화상 정도 확인', steps: ['식힙니다.'], go_er: '응급실로 가세요.' }],
    }
    const w = mount(CautionBanner, { props: { notice } })

    expect(w.find('[data-test="caution-banner"]').attributes('role')).toBe('status')
    expect(w.text()).toContain(notice.title)
    expect(w.text()).toContain(notice.message)
    expect(w.findAll('[data-test="caution-reason"]')).toHaveLength(1)
    expect(w.find('[data-test="caution-advice"]').text()).toContain('119')
    expect(w.find('[data-test="caution-guidance"]').text()).toContain('식힙니다.')
    expect(w.find('[data-test="caution-guidance"]').text()).toContain('응급실로 가세요.')
  })

  it('appears on a caution result above the department, and never on normal or emergency ones', () => {
    const w = mount(ResultView, { props: { result: caution } })
    const html = w.html()
    expect(w.find('[data-test="caution-banner"]').exists()).toBe(true)
    expect(html.indexOf('caution-banner')).toBeLessThan(html.indexOf('권장 진료과'))
    expect(mount(ResultView, { props: { result: normal } }).find('[data-test="caution-banner"]').exists()).toBe(false)
    expect(mount(ResultView, { props: { result: emergency } }).find('[data-test="caution-banner"]').exists()).toBe(false)
  })

  it('shows a name notice right under a disease that carries one', () => {
    const result = {
      ...normal,
      predictions: normal.predictions.map((p, i) => (i === 0 ? { ...p, name_notice: '의료진의 진단이 아닙니다.' } : p)),
    }
    const w = mount(ResultView, { props: { result } })
    const items = w.findAll('[data-test="prediction"]')
    expect(items[0]!.find('[data-test="name-notice"]').text()).toBe('의료진의 진단이 아닙니다.')
    expect(items[1]!.find('[data-test="name-notice"]').exists()).toBe(false)
  })
})
