import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import { DEPARTMENTS } from '../../features/hospitals/departments'
import DepartmentQuickPick from '../DepartmentQuickPick.vue'
import { COMMON_DEPARTMENTS, MORE_DEPARTMENTS } from '../../stores/departments'

const names = (w: ReturnType<typeof mount>) => w.findAll('[data-test="department"]').map((b) => b.find('.name').text())

describe('DepartmentQuickPick', () => {
  it('shows the common departments first', () => {
    const w = mount(DepartmentQuickPick)

    expect(w.find('h2').text()).toBe('진료과를 이미 알고 있다면')
    expect(names(w)).toEqual([
      '내과',
      '이비인후과',
      '정형외과',
      '소아청소년과',
      '피부과',
      '안과',
      '산부인과',
      '비뇨의학과',
      '신경과',
      '정신건강의학과',
    ])
  })

  it('shows the rest with "더 보기", never the emergency department', async () => {
    const w = mount(DepartmentQuickPick)
    const more = w.find('[data-test="more-departments"]')
    expect(more.attributes('aria-expanded')).toBe('false')

    await more.trigger('click')

    expect(more.attributes('aria-expanded')).toBe('true')
    expect(names(w)).toHaveLength(COMMON_DEPARTMENTS.length + MORE_DEPARTMENTS.length)
    expect(names(w)).toContain('가정의학과')
    expect(names(w)).toContain('치과')
    expect(names(w)).not.toContain('응급의학과')
  })

  it('describes each common department with an icon and typical symptoms', () => {
    const w = mount(DepartmentQuickPick)
    const first = w.findAll('[data-test="department"]')[0]!
    expect(first.find('.desc').text()).toContain('감기')
    expect(first.find('svg').attributes('aria-hidden')).toBe('true')
    expect(w.findAll('[data-test="department"] .desc')).toHaveLength(COMMON_DEPARTMENTS.length)
  })

  it('emits the department code', async () => {
    const w = mount(DepartmentQuickPick)

    await w.findAll('[data-test="department"]').find((b) => b.find('.name').text() === '안과')!.trigger('click')

    expect(w.emitted('pick')).toEqual([['12']])
  })
})

describe('department lists', () => {
  it('come from departments.csv and leave out emergency, lab-only and unsearchable departments', () => {
    const all = [...COMMON_DEPARTMENTS, ...MORE_DEPARTMENTS]
    const known = new Map(DEPARTMENTS.map((d) => [d.code, d.name]))

    for (const d of all) expect(known.get(d.code)).toBe(d.name)
    expect(new Set(all.map((d) => d.code)).size).toBe(all.length)
    expect(all.map((d) => d.code)).not.toContain('24')
    for (const code of ['00', '16', '17', '18', '19', '20', '22', '25', '26']) {
      expect(all.map((d) => d.code)).not.toContain(code)
    }
  })

  it('opens the realtime ER page from its own card before the departments', async () => {
    const w = mount(DepartmentQuickPick)
    const er = w.find('[data-test="er-entry"]')

    expect(er.text()).toContain('실시간 응급실')
    expect(er.text()).toContain('응급실 보기')
    expect(w.find('.departments > li:first-child [data-test="er-entry"]').exists()).toBe(true)
    await er.trigger('click')

    expect(w.emitted('emergency')).toHaveLength(1)
    expect(w.emitted('pick')).toBeUndefined()
  })
})
