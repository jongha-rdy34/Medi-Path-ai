import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

import DepartmentCard from '../DepartmentCard.vue'

describe('DepartmentCard (design 2026-12-21)', () => {
  it('shows the label, the department in large type, its icon and the two lines', () => {
    const w = mount(DepartmentCard, {
      props: { label: '권장 진료과', code: '01', name: '내과', line1: '이유 한 줄', line2: '안내 한 줄' },
    })
    expect(w.find('[data-test="department-label"]').text()).toBe('권장 진료과')
    expect(w.find('h2').text()).toBe('내과')
    expect(w.text()).toContain('이유 한 줄')
    expect(w.text()).toContain('안내 한 줄')
    expect(w.find('svg path').attributes('d')).toMatch(/^M6 3v6/)
  })

  it('scrolls to the hospitals below without changing the address', async () => {
    const target = document.createElement('div')
    target.id = 'nearby-hospitals'
    target.scrollIntoView = vi.fn<(arg?: boolean | ScrollIntoViewOptions) => void>()
    document.body.append(target)
    const w = mount(DepartmentCard, { props: { label: '선택한 진료과', code: '12', name: '안과', line1: 'x' } })

    const go = w.get('[data-test="to-hospitals"]')
    expect(go.text()).toContain('주변 안과 보기')
    await go.trigger('click')

    expect(target.scrollIntoView).toHaveBeenCalled()
    target.remove()
  })

  it('offers another department only when asked to', async () => {
    const plain = mount(DepartmentCard, { props: { label: 'a', code: '01', name: '내과', line1: 'x' } })
    expect(plain.find('[data-test="switch-department"]').exists()).toBe(false)

    const w = mount(DepartmentCard, { props: { label: 'a', code: '01', name: '내과', line1: 'x', switchable: true } })
    await w.get('[data-test="switch-department"]').trigger('click')
    expect(w.emitted('switch')).toHaveLength(1)
  })

  it('lists the symptoms it was based on when given', () => {
    const w = mount(DepartmentCard, {
      props: { label: 'a', code: '01', name: '내과', line1: 'x', symptoms: ['설사', '복통'] },
    })
    expect(w.findAll('[data-test="basis-symptom"]').map((e) => e.text())).toEqual(['설사', '복통'])
  })
})
