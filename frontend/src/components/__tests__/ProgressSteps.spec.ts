import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ProgressSteps from '../ProgressSteps.vue'

describe('ProgressSteps', () => {
  it('marks the current step and announces it', () => {
    const w = mount(ProgressSteps, { props: { step: 'analyze' } })

    const items = w.findAll('li')
    expect(items.map((li) => li.text())).toEqual(['증상 정리 중', '질환 분석 중', '결과'])
    expect(w.find('[aria-current="step"]').text()).toBe('질환 분석 중')
    expect(w.attributes('aria-live')).toBe('polite')
  })

  it('adds a calm note only when the answer is slower than usual', () => {
    const slow = mount(ProgressSteps, { props: { step: 'extract', slow: true } })
    expect(slow.find('[data-test="slow-note"]').text()).toBe('응답이 평소보다 늦어지고 있어요. 잠시만 기다려 주세요.')

    expect(mount(ProgressSteps, { props: { step: 'extract' } }).find('[data-test="slow-note"]').exists()).toBe(false)
  })
})
