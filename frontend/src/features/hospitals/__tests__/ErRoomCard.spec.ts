import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ErRoomCard from '../ErRoomCard.vue'
import type { EmergencyRoom } from '../types'

const room: EmergencyRoom = {
  emergency_room_id: 'E1',
  name: '예시권역응급센터',
  level: '권역응급의료센터',
  address: '서울특별시 중구 예시로 1',
  phone: '02-000-0000',
  er_phone: '02-000-1119',
  location: { lat: 37.56, lng: 126.98 },
  distance_m: 420,
  bed_status: 'available',
  beds: { available: 14, total: 28, pediatric_available: 3 },
  equipment: { ct: true, mri: false, angiography: null, ventilator: true },
  ambulance: true,
  updated_at: '2026-12-21T14:12:00+09:00',
}

const tiles = (w: ReturnType<typeof mount>) =>
  w.findAll('[data-test="er-tile"]').map((t) => `${t.find('small').text()} ${t.find('b').text()}`)

describe('ErRoomCard (design A, 2026-12-21)', () => {
  it('shows a row of tiles: pediatric beds, then each piece of equipment', () => {
    const w = mount(ErRoomCard, { props: { room, rank: 1 } })

    expect(tiles(w)).toEqual(['응급실 소아 3', 'CT 가능', 'MRI 불가', '혈관조영 –', '인공호흡기 가능'])
  })

  it('marks a pediatric count of 0 as none and an unknown one as –', () => {
    const none = mount(ErRoomCard, { props: { room: { ...room, beds: { ...room.beds, pediatric_available: 0 } }, rank: 1 } })
    const unknown = mount(ErRoomCard, {
      props: { room: { ...room, beds: { ...room.beds, pediatric_available: null } }, rank: 1 },
    })

    expect(tiles(none)[0]).toBe('응급실 소아 0')
    expect(none.find('[data-test="er-tile"]').classes()).toContain('no')
    expect(tiles(unknown)[0]).toBe('응급실 소아 –')
    expect(unknown.find('[data-test="er-tile"]').classes()).toContain('na')
  })

  it('says where the call goes: the ER number on the button, in the list and in the phone sheet', () => {
    for (const inSheet of [false, true]) {
      const w = mount(ErRoomCard, { props: { room, rank: 1, inSheet } })
      const call = w.find('[data-test="er-call"]')
      expect(call.attributes('href')).toBe('tel:02-000-1119')
      expect(call.text()).toContain('응급실 전화')
      expect(call.text()).toContain('02-000-1119')
    }
  })
})
