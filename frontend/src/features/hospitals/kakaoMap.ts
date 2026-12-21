// Kakao Maps JavaScript SDK wrapper (ported from prototypes/kakao-hospital-search/public/index.html).
// Docs: https://apis.map.kakao.com/web/guide/ (sdk.js?appkey=...&autoload=false, then kakao.maps.load)
// Region names: services library (&libraries=services), Geocoder.coord2RegionCode(lng, lat, cb).
// Fields: https://developers.kakao.com/docs/latest/ko/local/dev-guide (region_type H 행정동 / B 법정동,
// region_1depth_name 시도, region_2depth_name 시군구).
// The JavaScript key is visible to browsers; it is protected by the site domains registered in the
// Kakao Developers console (http://localhost:5173 for development).

import type { Hospital } from './types'

export interface LatLng {
  lat: number
  lng: number
}

export interface MapPlace {
  id: string
  name: string
  location: LatLng
  color?: string
}

export interface MapView {
  setCenter(p: LatLng): void
  setRange(p: LatLng, radius: number): void
  setHospitals(items: Hospital[], onSelect: (id: string) => void): void
  /** Numbered pins for anything with a place; `color` tints one pin (ER bed status). */
  setPlaces(items: MapPlace[], onSelect: (id: string) => void): void
  focus(id: string): void
  onMapClick(cb: (p: LatLng) => void): void
  destroy(): void
}

// Minimal typings for the parts of the SDK used here.
interface KLatLng {
  getLat(): number
  getLng(): number
}
interface KOverlay {
  setMap(map: KMap | null): void
}
interface KMap {
  setCenter(p: KLatLng): void
  panTo(p: KLatLng): void
  relayout(): void
  setDraggable(on: boolean): void
  setZoomable(on: boolean): void
  addControl(control: unknown, position: unknown): void
}
interface KRegion {
  region_type: string
  region_1depth_name: string
  region_2depth_name: string
}
interface KAddress {
  x: string
  y: string
  address_name: string
}
interface KPlace extends KAddress {
  place_name: string
  road_address_name: string
}
interface KGeocoder {
  coord2RegionCode(lng: number, lat: number, cb: (result: KRegion[], status: string) => void): void
  addressSearch(query: string, cb: (result: KAddress[], status: string) => void): void
}
interface KCircle extends KOverlay {
  setPosition(p: KLatLng): void
  setRadius(r: number): void
}
interface KakaoMaps {
  load(cb: () => void): void
  LatLng: new (lat: number, lng: number) => KLatLng
  Map: new (el: HTMLElement, opts: { center: KLatLng; level: number }) => KMap
  Marker: new (opts: { map: KMap; position: KLatLng; title?: string }) => KOverlay
  Circle: new (opts: Record<string, unknown>) => KCircle
  event: {
    addListener(target: unknown, type: string, cb: (e: { latLng: KLatLng }) => void): void
  }
  CustomOverlay: new (opts: {
    map: KMap
    position: KLatLng
    content: HTMLElement
    yAnchor?: number
    zIndex?: number
    clickable?: boolean
  }) => KOverlay & { setZIndex(z: number): void }
  ZoomControl: new () => unknown
  ControlPosition: { RIGHT: unknown }
  services: {
    Geocoder: new () => KGeocoder
    Places: new () => {
      keywordSearch(query: string, cb: (data: KPlace[], status: string) => void): void
    }
    Status: { OK: string }
  }
}
declare global {
  interface Window {
    kakao?: { maps: KakaoMaps }
  }
}

let loading: Promise<KakaoMaps> | null = null

function loadSdk(key: string): Promise<KakaoMaps> {
  if (window.kakao?.maps) {
    const maps = window.kakao.maps
    return new Promise((resolve) => maps.load(() => resolve(maps)))
  }
  loading ??= new Promise<KakaoMaps>((resolve, reject) => {
    const script = document.createElement('script')
    script.src = `https://dapi.kakao.com/v2/maps/sdk.js?appkey=${encodeURIComponent(key)}&libraries=services&autoload=false`
    script.async = true
    script.onload = () => {
      const maps = window.kakao?.maps
      if (!maps) return reject(new Error('카카오 지도 SDK를 읽지 못했어요.'))
      maps.load(() => resolve(maps))
    }
    script.onerror = () => {
      loading = null
      reject(new Error('카카오 지도 SDK를 불러오지 못했어요. 키와 등록된 도메인을 확인하세요.'))
    }
    document.head.appendChild(script)
  })
  return loading
}

// Numbered pins (same numbers as the list), drawn as CustomOverlay elements so they can carry a
// number and a selected state. Text nodes only, so names from the API cannot inject markup.
// Docs: https://apis.map.kakao.com/web/documentation/#CustomOverlay
const PIN = 'display:flex;flex-direction:column;align-items:center;padding:4px;border:0;background:none;cursor:pointer'
const DOT =
  'min-width:26px;height:26px;padding:0 5px;box-sizing:border-box;border-radius:999px;background:#1e6b66;color:#fff;' +
  'font:800 12px/1 "Noto Sans KR",system-ui,sans-serif;display:flex;align-items:center;justify-content:center;border:2px solid #fff;' +
  'box-shadow:0 2px 6px rgba(15,23,42,.25)'
const DOT_ON = ';background:#164e4a;transform:scale(1.2);box-shadow:0 0 0 5px rgba(30,107,102,.28)'
const TEAL = '#1e6b66'

function dotStyle(color: string | undefined, on: boolean): string {
  if (!color) return on ? DOT + DOT_ON : DOT
  const tint = `;background:${color}`
  return on ? `${DOT};background:${color};transform:scale(1.2);box-shadow:0 0 0 5px rgba(15,23,42,.22)` : DOT + tint
}

function pinElement(h: MapPlace, n: number, onSelect: (id: string) => void): { root: HTMLElement; dot: HTMLElement } {
  const root = document.createElement('button')
  root.type = 'button'
  root.style.cssText = PIN
  root.setAttribute('aria-label', `${n}. ${h.name}`)
  const dot = document.createElement('span')
  dot.style.cssText = dotStyle(h.color, false)
  dot.textContent = String(n)
  const stem = document.createElement('span')
  stem.style.cssText = `width:2px;height:8px;background:${h.color ?? TEAL}`
  root.append(dot, stem)
  root.addEventListener('click', (e) => {
    e.stopPropagation() // not a map click (that would move the search point)
    onSelect(h.id)
  })
  return { root, dot }
}

export async function createMapView(
  el: HTMLElement,
  center: LatLng,
  key: string | undefined = import.meta.env.VITE_KAKAO_MAP_JS_KEY,
): Promise<MapView> {
  if (!key) throw new Error('VITE_KAKAO_MAP_JS_KEY가 설정되지 않았어요.')
  const k = await loadSdk(key)
  const at = (p: LatLng) => new k.LatLng(p.lat, p.lng)

  const map = new k.Map(el, { center: at(center), level: 5 })
  // Zoom with the mouse wheel over the map and with two fingers on a phone (user, 2026-12-21:
  // buttons alone are too slow). The map sits in a fixed-height box, so the page still scrolls
  // outside it. With a mouse, the +/- control is there too.
  map.setZoomable(true)
  if (window.matchMedia?.('(pointer: fine)').matches) {
    map.addControl(new k.ZoomControl(), k.ControlPosition.RIGHT)
  }
  const blue = { strokeColor: '#1a73e8', fillColor: '#1a73e8' }
  const me = new k.Circle({
    ...blue,
    center: at(center),
    radius: 15,
    strokeWeight: 3,
    fillOpacity: 0.6,
    map,
  })
  const range = new k.Circle({
    ...blue,
    center: at(center),
    radius: 3000,
    strokeWeight: 1,
    strokeOpacity: 0.5,
    fillOpacity: 0.05,
    map,
  })
  type Pin = {
    overlay: KOverlay & { setZIndex(z: number): void }
    dot: HTMLElement
    place: MapPlace
  }
  let pins = new Map<string, Pin>()
  let focused: Pin | null = null

  const view: MapView = {
    setCenter(p) {
      me.setPosition(at(p))
      map.setCenter(at(p))
    },
    setRange(p, radius) {
      range.setPosition(at(p))
      range.setRadius(radius)
    },
    setHospitals(items, onSelect) {
      view.setPlaces(
        items.map((h) => ({ id: h.hospital_id, name: h.name, location: h.location })),
        onSelect,
      )
    },
    setPlaces(items, onSelect) {
      pins.forEach(({ overlay }) => overlay.setMap(null))
      pins = new Map()
      focused = null
      items.forEach((p, i) => {
        const { root, dot } = pinElement(p, i + 1, onSelect)
        const overlay = new k.CustomOverlay({
          map,
          position: at(p.location),
          content: root,
          yAnchor: 1,
          zIndex: 1,
          clickable: true,
        })
        pins.set(p.id, { overlay, dot, place: p })
      })
    },
    focus(id) {
      const pin = pins.get(id)
      if (!pin) return
      if (focused) {
        focused.dot.style.cssText = dotStyle(focused.place.color, false)
        focused.overlay.setZIndex(1)
      }
      pin.dot.style.cssText = dotStyle(pin.place.color, true)
      pin.overlay.setZIndex(2)
      focused = pin
      map.panTo(at(pin.place.location))
    },
    onMapClick(cb) {
      k.event.addListener(map, 'click', (e) => cb({ lat: e.latLng.getLat(), lng: e.latLng.getLng() }))
    },
    destroy() {
      pins.forEach(({ overlay }) => overlay.setMap(null))
      pins.clear()
    },
  }
  return view
}

export interface Region {
  sido: string
  sigungu: string
}

/** 시도·시군구 for a point (행정동 result first), from the Kakao services library. */
export async function regionOf(
  p: LatLng,
  key: string | undefined = import.meta.env.VITE_KAKAO_MAP_JS_KEY,
): Promise<Region> {
  if (!key) throw new Error('VITE_KAKAO_MAP_JS_KEY가 설정되지 않았어요.')
  const k = await loadSdk(key)
  return new Promise((resolve, reject) => {
    new k.services.Geocoder().coord2RegionCode(p.lng, p.lat, (result, status) => {
      const r = result?.find((x) => x.region_type === 'H') ?? result?.[0]
      if (status !== k.services.Status.OK || !r) return reject(new Error('지역 이름을 찾지 못했어요.'))
      resolve({ sido: r.region_1depth_name, sigungu: r.region_2depth_name })
    })
  })
}

export interface MiniMap {
  setCenter(p: LatLng): void
}

/** A small map that only shows a point: no dragging or wheel zoom, so the page keeps scrolling. */
export async function createMiniMap(
  el: HTMLElement,
  center: LatLng,
  key: string | undefined = import.meta.env.VITE_KAKAO_MAP_JS_KEY,
): Promise<MiniMap> {
  if (!key) throw new Error('VITE_KAKAO_MAP_JS_KEY가 설정되지 않았어요.')
  const k = await loadSdk(key)
  const at = (p: LatLng) => new k.LatLng(p.lat, p.lng)
  const map = new k.Map(el, { center: at(center), level: 4 })
  map.setDraggable(false)
  map.setZoomable(false)
  let marker = new k.Marker({ map, position: at(center), title: '내 위치' })
  return {
    setCenter(p) {
      marker.setMap(null)
      marker = new k.Marker({ map, position: at(p), title: '내 위치' })
      map.setCenter(at(p))
    },
  }
}

export interface FoundPlace {
  location: LatLng
  label: string
}

/** A place the user typed: an address first (Geocoder.addressSearch), else a building or place name
 *  (Places.keywordSearch). Null when neither finds it. Only the query goes to Kakao; nothing is kept.
 *  Docs: https://apis.map.kakao.com/web/documentation/#services_Geocoder_addressSearch
 *        https://apis.map.kakao.com/web/documentation/#services_Places_keywordSearch */
export async function findPlace(
  query: string,
  key: string | undefined = import.meta.env.VITE_KAKAO_MAP_JS_KEY,
): Promise<FoundPlace | null> {
  if (!key) throw new Error('VITE_KAKAO_MAP_JS_KEY가 설정되지 않았어요.')
  const k = await loadSdk(key)
  const OK = k.services.Status.OK
  const at = (r: KAddress) => ({ lat: Number(r.y), lng: Number(r.x) })
  const address = await new Promise<FoundPlace | null>((resolve) =>
    new k.services.Geocoder().addressSearch(query, (result, status) => {
      const r = status === OK ? result?.[0] : undefined
      resolve(r ? { location: at(r), label: r.address_name } : null)
    }),
  )
  if (address) return address
  return new Promise<FoundPlace | null>((resolve) =>
    new k.services.Places().keywordSearch(query, (data, status) => {
      const r = status === OK ? data?.[0] : undefined
      resolve(r ? { location: at(r), label: `${r.place_name} (${r.road_address_name || r.address_name})` } : null)
    }),
  )
}
