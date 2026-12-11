import { describe, it, expect, vi } from 'vitest'

import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import App from '../App.vue'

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

    await wrapper.findAll('[data-test="department"]').find((b) => b.text() === '이비인후과')!.trigger('click')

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
    await wrapper.findAll('[data-test="department"]').find((b) => b.text() === '안과')!.trigger('click')

    await wrapper.find('[data-test="back"]').trigger('click')
    await flushPromises()

    expect(back).toHaveBeenCalled()
    expect(wrapper.find('textarea').exists()).toBe(true)
    back.mockRestore()
    wrapper.unmount()
  })
})
