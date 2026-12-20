import { describe, it, expect, vi } from 'vitest'

import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import App from '../App.vue'
import { resetMyLocation } from '../features/hospitals/myLocation'

describe('App', () => {
  it('renders the service title, the symptom input and the medical notice', () => {
    const wrapper = mount(App, { global: { plugins: [createPinia()] } })
    expect(wrapper.find('h1').text()).toBe('MediPath')
    expect(wrapper.text()).toContain('증상에서 진료까지, 더 나은 의료 선택의 시작')
    expect(wrapper.find('textarea').exists()).toBe(true)
    expect(wrapper.find('[data-test="disclaimer"]').text()).toContain('의학적 진단이 아니며')
  })
})

describe('App department quick pick', () => {
  const HospitalFinder = {
    props: ['department'],
    template: '<section data-test="hospital-finder" :data-department="department" />',
  }

  it('opens the hospital finder for the picked department and goes back with the browser', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    const wrapper = mount(App, { global: { plugins: [createPinia()], stubs: { HospitalFinder } } })

    await wrapper.findAll('[data-test="department"]').find((b) => b.find('.name').text() === '이비인후과')!.trigger('click')

    const finder = wrapper.find('[data-test="hospital-finder"]')
    expect(finder.attributes('data-department')).toBe('13')
    expect(wrapper.text()).toContain('선택한 진료과의 주변 병원입니다.')
    expect(wrapper.text()).toContain('119')
    expect(wrapper.find('textarea').exists()).toBe(false)
    expect(fetchSpy).not.toHaveBeenCalled()
    expect(history.state).toMatchObject({ view: 'department', code: '13' })

    window.dispatchEvent(new PopStateEvent('popstate', { state: null }))
    await flushPromises()

    expect(wrapper.find('[data-test="hospital-finder"]').exists()).toBe(false)
    expect(wrapper.find('textarea').exists()).toBe(true)
    fetchSpy.mockRestore()
    wrapper.unmount()
  })

  it('has a back button that returns to the first screen', async () => {
    const back = vi.spyOn(history, 'back').mockImplementation(() =>
      window.dispatchEvent(new PopStateEvent('popstate', { state: null })),
    )
    const wrapper = mount(App, { global: { plugins: [createPinia()], stubs: { HospitalFinder } } })
    await wrapper.findAll('[data-test="department"]').find((b) => b.find('.name').text() === '안과')!.trigger('click')

    await wrapper.find('[data-test="back"]').trigger('click')
    await flushPromises()

    expect(back).toHaveBeenCalled()
    expect(wrapper.find('textarea').exists()).toBe(true)
    back.mockRestore()
    wrapper.unmount()
  })
})

describe('App home (2026-12-20 design proposal)', () => {
  it('shows the 119 strip, the location chip, the map card and the guide card before the first message', () => {
    resetMyLocation()
    const wrapper = mount(App, { global: { plugins: [createPinia()] } })
    expect(wrapper.find('[data-test="urgent-strip"] a[href="tel:119"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="location-chip"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="nearby-map-card"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="guide-card"]').text()).toContain('Gemini')
    expect(wrapper.find('main').classes()).toContain('wide')
    wrapper.unmount()
  })

  it('takes the map card button to the department picker', async () => {
    const wrapper = mount(App, { global: { plugins: [createPinia()] }, attachTo: document.body })
    const heading = wrapper.find('#quick-pick-title').element as HTMLElement
    heading.scrollIntoView = vi.fn<(arg?: boolean | ScrollIntoViewOptions) => void>()

    await wrapper.find('[data-test="map-find"]').trigger('click')

    expect(heading.scrollIntoView).toHaveBeenCalled()
    expect(document.activeElement).toBe(heading)
    wrapper.unmount()
  })
})

describe('App logo', () => {
  const HospitalFinder = { props: ['department'], template: '<section data-test="hospital-finder" />' }

  it('is a link home that clears the conversation', async () => {
    const pinia = createPinia()
    const wrapper = mount(App, { global: { plugins: [pinia] } })
    const { useTriageStore } = await import('../stores/triage')
    const store = useTriageStore()
    const reset = vi.spyOn(store, 'reset')

    const home = wrapper.get('[data-test="home-link"]')
    expect(home.attributes('href')).toBe('/')
    expect(home.attributes('aria-label')).toBe('MediPath 처음 화면으로')
    await home.trigger('click')

    expect(reset).toHaveBeenCalled()
    wrapper.unmount()
  })

  it('leaves the department view through the browser history', async () => {
    const back = vi.spyOn(history, 'back').mockImplementation(() =>
      window.dispatchEvent(new PopStateEvent('popstate', { state: null })),
    )
    const wrapper = mount(App, { global: { plugins: [createPinia()], stubs: { HospitalFinder } } })
    await wrapper.findAll('[data-test="department"]').find((b) => b.find('.name').text() === '안과')!.trigger('click')

    await wrapper.get('[data-test="home-link"]').trigger('click')
    await flushPromises()

    expect(back).toHaveBeenCalled()
    expect(wrapper.find('[data-test="hospital-finder"]').exists()).toBe(false)
    back.mockRestore()
    wrapper.unmount()
  })
})
