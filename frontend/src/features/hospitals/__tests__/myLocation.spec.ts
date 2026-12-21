import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'

vi.mock('../kakaoMap', () => ({ regionOf: vi.fn<typeof import('../kakaoMap').regionOf>() }))

import { regionOf } from '../kakaoMap'
import { resetMyLocation, shortRegion, useMyLocation } from '../myLocation'

const HERE = { lat: 37.4979, lng: 127.0276 }

function fakeGeolocation(result: 'ok' | number) {
  const getCurrentPosition = vi.fn<(ok: PositionCallback, fail: PositionErrorCallback) => void>((ok, fail) => {
    if (result === 'ok') ok({ coords: { latitude: HERE.lat, longitude: HERE.lng } } as GeolocationPosition)
    else fail({ code: result } as GeolocationPositionError)
  })
  vi.stubGlobal('navigator', { ...navigator, geolocation: { getCurrentPosition } })
  return getCurrentPosition
}

function fakePermission(state: PermissionState | null) {
  const query = vi.fn<() => Promise<PermissionStatus>>(async () => ({ state }) as PermissionStatus)
  const current = globalThis.navigator
  vi.stubGlobal('navigator', { ...current, permissions: state === null ? undefined : { query } })
  return query
}

beforeEach(() => {
  resetMyLocation()
  vi.mocked(regionOf).mockReset()
})
afterEach(() => vi.unstubAllGlobals())

describe('shortRegion', () => {
  it('shortens the 시도 the way people say it and keeps the 시군구', () => {
    expect(shortRegion('서울특별시', '강남구')).toBe('서울 강남구')
    expect(shortRegion('경기도', '성남시 분당구')).toBe('경기 성남시 분당구')
    expect(shortRegion('충청북도', '청주시')).toBe('충북 청주시')
    expect(shortRegion('전남광주통합특별시', '서구')).toBe('전남광주 서구')
    expect(shortRegion('강원특별자치도', '춘천시')).toBe('강원 춘천시')
    expect(shortRegion('세종특별자치시', '')).toBe('세종')
    expect(shortRegion('새로운도', '어딘가')).toBe('새로운도 어딘가')
  })
})

describe('useMyLocation', () => {
  it('starts with no location and never asks for permission by itself', () => {
    const geo = fakeGeolocation('ok')
    const { state } = useMyLocation()
    expect(state.status).toBe('idle')
    expect(state.coords).toBeNull()
    expect(geo).not.toHaveBeenCalled()
  })

  it('asks the browser on request and names the region', async () => {
    fakeGeolocation('ok')
    vi.mocked(regionOf).mockResolvedValue({ sido: '서울특별시', sigungu: '강남구' })
    const { state, request } = useMyLocation()

    request()
    await flushPromises()

    expect(state.status).toBe('ready')
    expect(state.coords).toEqual(HERE)
    expect(state.source).toBe('gps')
    expect(state.label).toBe('서울 강남구')
    expect(regionOf).toHaveBeenCalledWith(HERE)
  })

  it('keeps the location when the region name cannot be found', async () => {
    fakeGeolocation('ok')
    vi.mocked(regionOf).mockRejectedValue(new Error('no key'))
    const { state, request } = useMyLocation()

    request()
    await flushPromises()

    expect(state.status).toBe('ready')
    expect(state.coords).toEqual(HERE)
    expect(state.label).toBe('현재 위치')
  })

  it('reports a refused permission', async () => {
    fakeGeolocation(1)
    const { state, request } = useMyLocation()

    request()
    await flushPromises()

    expect(state.status).toBe('denied')
    expect(state.coords).toBeNull()
    expect(state.message).toContain('위치 권한')
  })

  it('reports a browser without geolocation', () => {
    vi.stubGlobal('navigator', { ...navigator, geolocation: undefined })
    const { state, request } = useMyLocation()

    request()

    expect(state.status).toBe('unavailable')
  })

  it('locates on its own only when permission was already granted', async () => {
    const geo = fakeGeolocation('ok')
    vi.mocked(regionOf).mockResolvedValue({ sido: '서울특별시', sigungu: '강남구' })
    fakePermission('prompt')
    await useMyLocation().restore()
    expect(geo).not.toHaveBeenCalled()

    fakePermission('granted')
    await useMyLocation().restore()
    await flushPromises()
    expect(geo).toHaveBeenCalledTimes(1)
    expect(useMyLocation().state.label).toBe('서울 강남구')
  })

  it('does nothing on restore when the Permissions API is missing', async () => {
    const geo = fakeGeolocation('ok')
    fakePermission(null)
    await useMyLocation().restore()
    expect(geo).not.toHaveBeenCalled()
  })

  it('shares one location between components and remembers a map pick', async () => {
    vi.mocked(regionOf).mockResolvedValue({ sido: '부산광역시', sigungu: '해운대구' })
    useMyLocation().pick({ lat: 35.16, lng: 129.16 })
    await flushPromises()

    const other = useMyLocation()
    expect(other.state.coords).toEqual({ lat: 35.16, lng: 129.16 })
    expect(other.state.source).toBe('map')
    expect(other.state.label).toBe('부산 해운대구')
  })

  it('ignores a late region answer for an older location', async () => {
    let first!: (r: { sido: string; sigungu: string }) => void
    vi.mocked(regionOf)
      .mockReturnValueOnce(new Promise((resolve) => (first = resolve)))
      .mockResolvedValueOnce({ sido: '부산광역시', sigungu: '해운대구' })
    const { state, pick } = useMyLocation()

    pick({ lat: 37.5, lng: 127 })
    pick({ lat: 35.16, lng: 129.16 })
    await flushPromises()
    first({ sido: '서울특별시', sigungu: '강남구' })
    await flushPromises()

    expect(state.label).toBe('부산 해운대구')
  })

  it('keeps a typed place with its own name, without a region lookup', () => {
    const { state, setPlace } = useMyLocation()
    setPlace({ lat: 37.5665, lng: 126.978 }, '서울 중구 세종대로 110')
    expect(state.source).toBe('address')
    expect(state.label).toBe('서울 중구 세종대로 110')
    expect(regionOf).not.toHaveBeenCalled()
  })
})
