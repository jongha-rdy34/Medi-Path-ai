import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../kakaoMap', () => ({
  regionOf: vi.fn<typeof import('../kakaoMap').regionOf>(),
  createMiniMap: vi.fn<typeof import('../kakaoMap').createMiniMap>(),
}))

import { createMiniMap, regionOf } from '../kakaoMap'
import LocationChip from '../LocationChip.vue'
import NearbyMapCard from '../NearbyMapCard.vue'
import { resetMyLocation } from '../myLocation'

function geolocation(result: 'ok' | number) {
  const getCurrentPosition = vi.fn<(ok: PositionCallback, fail: PositionErrorCallback) => void>((ok, fail) => {
    if (result === 'ok') ok({ coords: { latitude: 37.4979, longitude: 127.0276 } } as GeolocationPosition)
    else fail({ code: result } as GeolocationPositionError)
  })
  vi.stubGlobal('navigator', { ...navigator, geolocation: { getCurrentPosition }, permissions: undefined })
  return getCurrentPosition
}

beforeEach(() => {
  vi.unstubAllGlobals()
  resetMyLocation()
  vi.mocked(regionOf).mockReset().mockResolvedValue({ sido: '서울특별시', sigungu: '강남구' })
  vi.mocked(createMiniMap).mockReset().mockResolvedValue({ setCenter: vi.fn<(p: { lat: number; lng: number }) => void>() })
})

describe('LocationChip', () => {
  it('offers a button to set the location and asks only when pressed', async () => {
    const geo = geolocation('ok')
    const w = mount(LocationChip)
    await flushPromises()

    const button = w.get('[data-test="location-chip"]')
    expect(button.text()).toContain('내 위치 설정')
    expect(geo).not.toHaveBeenCalled()

    await button.trigger('click')
    await flushPromises()

    expect(geo).toHaveBeenCalledTimes(1)
    expect(button.text()).toContain('서울 강남구')
    expect(button.attributes('aria-label')).toBe('현재 위치 서울 강남구, 눌러서 다시 찾기')
  })

  it('explains a refused permission', async () => {
    geolocation(1)
    const w = mount(LocationChip)
    await w.get('[data-test="location-chip"]').trigger('click')
    await flushPromises()

    expect(w.get('[data-test="location-chip"]').text()).toContain('위치 권한 필요')
    expect(w.get('[data-test="location-status"]').text()).toContain('위치 권한이 거부되었어요')
  })

  it('finds the location on its own when permission was granted before', async () => {
    const geo = geolocation('ok')
    const query = vi.fn<() => Promise<{ state: string }>>(async () => ({ state: 'granted' }))
    vi.stubGlobal('navigator', { ...navigator, permissions: { query } })
    const w = mount(LocationChip)
    await flushPromises()

    expect(query).toHaveBeenCalledWith({ name: 'geolocation' })
    expect(geo).toHaveBeenCalledTimes(1)
    expect(w.text()).toContain('서울 강남구')
  })
})

describe('NearbyMapCard', () => {
  it('asks for the location from the card and then shows the map', async () => {
    geolocation('ok')
    const w = mount(NearbyMapCard)
    expect(w.find('[data-test="mini-map"]').exists()).toBe(false)
    expect(createMiniMap).not.toHaveBeenCalled()

    await w.get('[data-test="map-locate"]').trigger('click')
    await flushPromises()

    expect(w.find('[data-test="mini-map"]').exists()).toBe(true)
    expect(createMiniMap).toHaveBeenCalledWith(expect.any(HTMLElement), { lat: 37.4979, lng: 127.0276 })
    expect(w.text()).toContain('서울 강남구')
    expect(w.text()).not.toContain('가장 가까운')
  })

  it('emits find from its button', async () => {
    geolocation('ok')
    const w = mount(NearbyMapCard)
    await w.get('[data-test="map-find"]').trigger('click')
    expect(w.emitted('find')).toHaveLength(1)
  })

  it('keeps the card usable when the map cannot load', async () => {
    geolocation('ok')
    vi.mocked(createMiniMap).mockRejectedValue(new Error('no key'))
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    const w = mount(NearbyMapCard)
    await w.get('[data-test="map-locate"]').trigger('click')
    await flushPromises()

    expect(w.get('[data-test="mini-map-error"]').text()).toContain('지도를 불러오지 못했어요')
    expect(w.find('[data-test="map-find"]').exists()).toBe(true)
  })
})
