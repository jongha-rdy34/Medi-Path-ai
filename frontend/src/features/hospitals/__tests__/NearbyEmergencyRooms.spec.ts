import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import NearbyEmergencyRooms from '../NearbyEmergencyRooms.vue'
import type { EmergencyRoom, EmergencyRoomSearchResponse } from '../types'

type FetchFn = (url: string) => Promise<{ ok: boolean; status: number; json: () => Promise<unknown> }>
let fetchMock: ReturnType<typeof vi.fn<FetchFn>>

function room(over: Partial<EmergencyRoom> = {}): EmergencyRoom {
  return {
    emergency_room_id: 'E1',
    name: '예시권역응급센터',
    level: '권역응급의료센터',
    address: '서울특별시 예시로 1',
    phone: '02-000-1000',
    er_phone: '02-000-0001',
    location: { lat: 37.5, lng: 127.03 },
    distance_m: 420,
    bed_status: 'available',
    beds: { available: 14, total: 28, pediatric_available: 3 },
    equipment: { ct: true, mri: true, angiography: null, ventilator: null },
    ambulance: true,
    updated_at: '2026-12-11T14:15:00+09:00',
    ...over,
  }
}

function response(over: Partial<EmergencyRoomSearchResponse> = {}): EmergencyRoomSearchResponse {
  return {
    total: 3,
    collected_at: '2026-12-11T14:20:00+09:00',
    stale: false,
    notice: '가용 병상은 실시간과 다를 수 있으니 방문 전에 전화로 확인하세요. 위급하면 바로 119에 연락하세요.',
    items: [
      room(),
      room({
        emergency_room_id: 'E2',
        name: '과밀센터',
        distance_m: 1530,
        bed_status: 'overcrowded',
        beds: { available: -39, total: 52, pediatric_available: null },
      }),
      room({
        emergency_room_id: 'E3',
        name: '정보없음병원',
        distance_m: 2870,
        bed_status: 'unknown',
        beds: { available: null, total: null, pediatric_available: null },
        er_phone: null,
        updated_at: null,
      }),
    ],
    ...over,
  }
}

function replyWith(body: unknown, status = 200) {
  fetchMock.mockResolvedValue({ ok: status < 400, status, json: async () => body })
}

const UNAVAILABLE = {
  code: 'emergency_source_unavailable',
  message: '응급실 정보를 잠시 불러올 수 없습니다. 위급하면 바로 119에 연락하세요.',
}

function searchUrl(call = 1) {
  return new URL(String(fetchMock.mock.calls[call]?.[0]), 'http://test')
}

function geolocation(result: 'ok' | 'denied' | 'missing') {
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value:
      result === 'missing'
        ? undefined
        : {
            getCurrentPosition: (ok: PositionCallback, err: PositionErrorCallback) => {
              if (result === 'ok') ok({ coords: { latitude: 37.4979, longitude: 127.0276 } } as GeolocationPosition)
              else err({ code: 1, PERMISSION_DENIED: 1 } as GeolocationPositionError)
            },
          },
  })
}

async function mountList() {
  const w = mount(NearbyEmergencyRooms)
  await flushPromises()
  return w
}

beforeEach(() => {
  fetchMock = vi.fn<FetchFn>()
  vi.stubGlobal('fetch', fetchMock)
  replyWith(response())
  geolocation('ok')
})

describe('NearbyEmergencyRooms', () => {
  it('asks the API with the current position and lists rooms nearest first', async () => {
    const w = await mountList()

    const url = searchUrl()
    expect(url.pathname).toBe('/api/emergency-rooms')
    expect(url.searchParams.get('lat')).toBe('37.4979')
    expect(url.searchParams.get('lng')).toBe('127.0276')
    const names = w.findAll('[data-test="er-name"]').map((n) => n.text())
    expect(names).toEqual(['예시권역응급센터', '과밀센터', '정보없음병원'])
    expect(w.text()).toContain('420m')
    expect(w.text()).toContain('1.5km')
  })

  it('always shows the notice and the collection time', async () => {
    const w = await mountList()

    expect(w.find('[data-test="er-notice"]').text()).toContain('119')
    expect(w.text()).toContain('14:20 기준')
  })

  it('labels beds by status, never shows a negative count', async () => {
    const w = await mountList()
    const badges = w.findAll('[data-test="er-beds"]').map((b) => b.text())

    expect(badges[0]).toBe('남은 병상 14')
    expect(badges[1]).toBe('과밀')
    expect(badges[2]).toBe('병상 정보 없음')
    expect(w.text()).not.toContain('-39')
  })

  it('shows full rooms as 만석', async () => {
    replyWith(response({ items: [room({ bed_status: 'full', beds: { available: 0, total: 10, pediatric_available: null } })] }))
    const w = await mountList()

    expect(w.find('[data-test="er-beds"]').text()).toBe('만석')
  })

  it('links the ER phone and shows the number as text, falling back to the main phone', async () => {
    const w = await mountList()
    const links = w.findAll('[data-test="er-call"]')

    expect(links[0]?.attributes('href')).toBe('tel:02-000-0001')
    expect(links[0]?.text()).toContain('02-000-0001')
    expect(links[2]?.attributes('href')).toBe('tel:02-000-1000')
  })

  it('shows when the hospital entered the bed numbers', async () => {
    const w = await mountList()
    const items = w.findAll('[data-test="er-item"]')

    expect(items[0]?.text()).toContain('14:15 입력')
    expect(items[2]?.text()).not.toContain('입력')
  })

  it('warns when the data is stale', async () => {
    replyWith(response({ stale: true }))
    const w = await mountList()

    expect(w.find('[data-test="er-stale"]').exists()).toBe(true)
  })

  it('says so when no ER is nearby', async () => {
    replyWith(response({ total: 0, items: [] }))
    const w = await mountList()

    expect(w.find('[data-test="er-empty"]').text()).toContain('119')
  })

  it('first checks that data exists with a fixed point, not the user position', async () => {
    await mountList()

    const probe = searchUrl(0)
    expect(probe.pathname).toBe('/api/emergency-rooms')
    expect([probe.searchParams.get('lat'), probe.searchParams.get('lng')]).toEqual(['0', '0'])
  })

  it('hides itself and never asks for location when nothing is collected (503)', async () => {
    replyWith(UNAVAILABLE, 503)
    const ask = vi.fn<(ok: PositionCallback) => void>()
    Object.defineProperty(navigator, 'geolocation', { configurable: true, value: { getCurrentPosition: ask } })
    const w = await mountList()

    expect(ask).not.toHaveBeenCalled()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(w.find('[data-test="nearby-er"]').exists()).toBe(false)
  })

  it('hides itself when the search itself returns 503', async () => {
    fetchMock
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => response({ total: 0, items: [] }) })
      .mockResolvedValueOnce({ ok: false, status: 503, json: async () => UNAVAILABLE })
    const w = await mountList()

    expect(w.find('[data-test="nearby-er"]').exists()).toBe(false)
  })

  it('shows other server errors with the 119 message', async () => {
    fetchMock
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => response({ total: 0, items: [] }) })
      .mockResolvedValueOnce({
        ok: false,
        status: 500,
        json: async () => ({ code: 'internal_error', message: '응급실 정보를 불러오지 못했어요. 위급하면 바로 119에 연락하세요.' }),
      })
    const w = await mountList()

    expect(w.find('[data-test="er-error"]').text()).toContain('119')
  })

  it('explains a denied location and still points to 119', async () => {
    geolocation('denied')
    const w = await mountList()

    expect(fetchMock).toHaveBeenCalledTimes(1) // only the data check, never with a position
    expect(w.find('[data-test="er-error"]').text()).toContain('위치 권한')
    expect(w.find('[data-test="er-error"]').text()).toContain('119')
  })

  it('lets the user retry', async () => {
    geolocation('denied')
    const w = await mountList()
    geolocation('ok')

    await w.find('[data-test="er-retry"]').trigger('click')
    await flushPromises()

    expect(w.findAll('[data-test="er-item"]')).toHaveLength(3)
  })
})
