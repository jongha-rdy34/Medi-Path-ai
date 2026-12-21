import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { TriageResult } from '../../api/types'
import examples from '../../mocks/examples.json'
import EmergencyBanner from '../EmergencyBanner.vue'
import ResultView from '../ResultView.vue'

const normal = examples.result.normal as TriageResult
const emergency = examples.result.emergency as TriageResult

describe('ResultView', () => {
  it('shows top-3 likelihood labels without any percentage, the department and the disclaimer', () => {
    const w = mount(ResultView, { props: { result: normal } })

    expect(w.findAll('[data-test="prediction"]')).toHaveLength(3)
    expect(w.text()).toContain('위장염')
    expect(w.findAll('[data-test="likelihood"]').map((e) => e.text())).toEqual([
      '가능성 보통',
      '가능성 보통',
      '가능성 낮음',
    ])
    expect(w.text()).not.toMatch(/\d\s*%/)
    expect(w.find('.bar').exists()).toBe(false)
    expect(w.text()).toContain('내과')
    expect(w.find('[data-test="disclaimer"]').text()).toContain('의학적 진단이 아니며')
  })

  it('says it is not a medical judgement right under the diseases, not only at the bottom', () => {
    const w = mount(ResultView, { props: { result: normal } })
    const card = w.findAll('section.mp-card')[0]!
    expect(card.find('[data-test="disclaimer-short"]').text()).toBe('의학적 진단이 아니며 정확한 판단은 의료진에게 받아야 합니다.')
  })

  it('asks for feedback on a normal result but not on an emergency one', () => {
    expect(mount(ResultView, { props: { result: normal } }).find('[data-test="result-feedback"]').exists()).toBe(true)
    expect(mount(ResultView, { props: { result: emergency } }).find('[data-test="result-feedback"]').exists()).toBe(
      false,
    )
  })

  it('passes the recommended department code to the hospital finder slot', () => {
    const w = mount(ResultView, { props: { result: normal } })

    expect(w.find('[data-test="hospital-finder"]').attributes('data-department')).toBe('01')
  })

  it('replaces the hospital finder with 119 and the emergency-room finder in an emergency', () => {
    const w = mount(ResultView, { props: { result: emergency } })

    expect(w.find('[data-test="hospital-finder"]').exists()).toBe(false)
    expect(w.find('a[href="tel:119"]').exists()).toBe(true)
    expect(w.find('a[data-test="egen-link"]').attributes('href')).toMatch(/^https:\/\/www\.e-gen\.or\.kr/)
  })

  it('shows the note under a disease that is rare in Korea, and only there', () => {
    const rare: TriageResult = {
      ...normal,
      predictions: [
        { disease_id: 'hepatitis_a', disease_name_ko: 'A형 간염', probability: 0.32, likelihood: 'medium' },
        {
          disease_id: 'malaria',
          disease_name_ko: '말라리아',
          probability: 0.38,
          likelihood: 'medium',
          note: '국내에서는 드문 질환입니다. 최근 해외여행 이력이 있다면 의료진에게 꼭 알려 주세요.',
        },
        { disease_id: 'chicken_pox', disease_name_ko: '수두', probability: 0.08, likelihood: 'low' },
      ],
    }
    const w = mount(ResultView, { props: { result: rare } })

    const notes = w.findAll('[data-test="prediction-note"]')
    expect(notes).toHaveLength(1)
    expect(notes[0]!.text()).toContain('해외여행')
    const items = w.findAll('[data-test="prediction"]')
    expect(items[1]!.find('[data-test="prediction-note"]').exists()).toBe(true)
  })

  it('shows the order notice only when rare diseases changed the order', () => {
    const adjusted = mount(ResultView, { props: { result: { ...normal, order_adjusted: true } } })
    const notice = adjusted.find('[data-test="order-adjusted"]')
    expect(notice.text()).toBe('국내 발생 빈도를 반영해 순서를 조정했습니다.')
    const html = adjusted.html()
    expect(html.indexOf('data-test="order-adjusted"')).toBeLessThan(html.indexOf('data-test="prediction"'))

    expect(mount(ResultView, { props: { result: normal } }).find('[data-test="order-adjusted"]').exists()).toBe(false)
  })

  it('shows one or two items when the backend drops negligible ones', () => {
    const one: TriageResult = {
      ...normal,
      predictions: [{ disease_id: 'osteoarthritis', disease_name_ko: '골관절염', probability: 0.96, likelihood: 'high' }],
    }
    const w = mount(ResultView, { props: { result: one } })

    expect(w.findAll('[data-test="prediction"]')).toHaveLength(1)
    expect(w.find('[data-test="likelihood"]').text()).toBe('가능성 높음')
    expect(w.find('[data-test="order-adjusted"]').exists()).toBe(false)
  })

  it('puts the emergency banner above everything else', () => {
    const w = mount(ResultView, { props: { result: emergency } })

    const html = w.html()
    expect(html.indexOf('data-test="emergency-banner"')).toBeLessThan(html.indexOf('data-test="prediction"'))
  })
  it('on an emergency, folds the diseases into a reference under the ER finder and drops the department card', () => {
    const w = mount(ResultView, { props: { result: emergency } })

    const ref = w.find('details[data-test="emergency-reference"]')
    expect(ref.exists()).toBe(true)
    expect(ref.attributes('open')).toBeUndefined()
    expect(ref.findAll('[data-test="prediction"]').length).toBe(emergency.predictions.length)
    expect(w.find('[data-test="predictions"]').exists()).toBe(false)
    expect(w.find('[data-test="department-card"]').exists()).toBe(false)
  })

  it('hides the disease card when no symptom was found (contract 0.9.0: empty predictions)', () => {
    const none = {
      ...normal,
      predictions: [],
      order_adjusted: false,
      recommended_departments: [{ code: '23', name_ko: '가정의학과', reason: '증상을 특정하기 어려워요.' }],
    } as TriageResult
    const w = mount(ResultView, { props: { result: none } })

    expect(w.text()).not.toContain('가능성 있는 질환')
    expect(w.text()).toContain('가정의학과')
    expect(w.find('[data-test="disclaimer"]').text()).toContain('의학적 진단이 아니며')
  })
})

describe('EmergencyBanner', () => {
  it('links to 119 and lists the reasons', () => {
    const w = mount(EmergencyBanner, { props: { notice: emergency.emergency_notice! } })

    expect(w.find('a[href="tel:119"]').exists()).toBe(true)
    expect(w.text()).toContain('가슴 통증과 호흡곤란')
  })
})

describe('ResultView layout (design 2026-12-21: department, then diseases, then hospitals)', () => {
  it('puts the department card first, then the diseases, then the hospital finder', () => {
    const w = mount(ResultView, { props: { result: normal } })
    const el = (sel: string) => w.find(sel).element
    const before = (a: string, b: string) => Boolean(el(a).compareDocumentPosition(el(b)) & Node.DOCUMENT_POSITION_FOLLOWING)
    expect(before('[data-test="department-card"]', '[data-test="predictions"]')).toBe(true)
    expect(before('[data-test="predictions"]', '[data-test="hospital-finder"]')).toBe(true)
  })

  it('fills the department card from the summary: name, reason, basis symptoms, explanation', () => {
    const w = mount(ResultView, { props: { result: normal } })
    const card = w.find('[data-test="department-card"]')
    expect(card.find('[data-test="department-label"]').text()).toBe('권장 진료과')
    expect(card.find('h2').text()).toBe('내과')
    expect(card.text()).toContain(normal.department_summary!.reason)
    expect(card.findAll('[data-test="basis-symptom"]')).toHaveLength(normal.department_summary!.symptoms.length)
    expect(card.text()).toContain(normal.explanation)
  })

  it('gives the finder the department name for its labels', () => {
    const w = mount(ResultView, { props: { result: normal } })
    expect(w.find('[data-test="hospital-finder"]').attributes('aria-label')).toBe('내과 주변 병원 찾기')
    expect(w.find('#nearby-hospitals').text()).toContain('주변 내과')
  })
})
