import { mount } from '@vue/test-utils'
import { defineComponent } from 'vue'
import { describe, expect, it } from 'vitest'

import EmergencyRoomsPage from '../EmergencyRoomsPage.vue'

// The ER finder is tested on its own; here it is a stand-in that can report "hidden".
const Finder = defineComponent({ emits: ['hidden'], template: '<div data-test="nearby-er" @click="$emit(\'hidden\')" />' })

const mountPage = () => mount(EmergencyRoomsPage, { global: { stubs: { NearbyEmergencyRooms: Finder } } })

describe('EmergencyRoomsPage (실시간 응급실 from home, 2026-12-21)', () => {
  it('puts 119 first, then the nearby ER finder', () => {
    const w = mountPage()

    expect(w.find('h1').text()).toBe('실시간 응급실')
    expect(w.find('a[href="tel:119"]').text()).toContain('119')
    expect(w.find('[data-test="egen-link"]').attributes('href')).toMatch(/^https:\/\/www\.e-gen\.or\.kr/)
    expect(w.find('[data-test="nearby-er"]').exists()).toBe(true)
  })

  it('says where to look when the bed data cannot be shown', async () => {
    const w = mountPage()

    await w.find('[data-test="nearby-er"]').trigger('click')

    expect(w.find('[data-test="er-unavailable"]').text()).toContain('응급의료포털')
  })

  it('goes back with its back button', async () => {
    const w = mountPage()
    await w.find('[data-test="back"]').trigger('click')
    expect(w.emitted('back')).toHaveLength(1)
  })
})
