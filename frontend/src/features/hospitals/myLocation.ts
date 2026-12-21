// One "my location" for the whole page (header chip, home map card, HospitalFinder), so a place
// found or picked once is kept while the user moves between screens.
//
// Privacy (SPEC 6, AGENTS.md 4): the coordinates live only in this module's memory. They are never
// written to storage, logs or our database. They go only to our own /api/hospitals search and to
// Kakao (map and region name), the same as before.
//
// The browser is asked for permission only when the user presses a button (request), or silently
// when the user already allowed it on an earlier visit (restore, Permissions API).
import { reactive, readonly } from 'vue'

import { regionOf, type LatLng } from './kakaoMap'

export type LocationStatus = 'idle' | 'asking' | 'ready' | 'denied' | 'unavailable'

interface MyLocation {
  status: LocationStatus
  coords: LatLng | null
  source: 'gps' | 'map' | 'address' | null
  label: string
  message: string
}

const FALLBACK_LABEL = '현재 위치'

const GEO_ERRORS: Record<number, string> = {
  1: '위치 권한이 거부되었어요. 브라우저 설정에서 위치 권한을 허용해 주세요.',
  2: '현재 위치를 알 수 없어요.',
  3: '위치를 확인하는 데 시간이 너무 오래 걸렸어요.',
}

// How people say the 시도 (as Kakao's own short addresses do: "서울 강남구").
const SHORT_SIDO: Record<string, string> = {
  서울특별시: '서울',
  부산광역시: '부산',
  대구광역시: '대구',
  인천광역시: '인천',
  광주광역시: '광주',
  대전광역시: '대전',
  울산광역시: '울산',
  세종특별자치시: '세종',
  경기도: '경기',
  강원특별자치도: '강원',
  충청북도: '충북',
  충청남도: '충남',
  전북특별자치도: '전북',
  전라남도: '전남',
  전남광주통합특별시: '전남광주',
  경상북도: '경북',
  경상남도: '경남',
  제주특별자치도: '제주',
}

export function shortRegion(sido: string, sigungu: string): string {
  return [SHORT_SIDO[sido] ?? sido, sigungu].filter(Boolean).join(' ')
}

const state = reactive<MyLocation>({ status: 'idle', coords: null, source: null, label: '', message: '' })
let seq = 0

/** A place the user typed (the finder's location bar): its own name, no region lookup. */
function setPlace(p: LatLng, label: string) {
  seq++
  Object.assign(state, { coords: p, source: 'address', status: 'ready', message: '', label })
}

function set(p: LatLng, source: 'gps' | 'map') {
  const mine = ++seq
  state.coords = p
  state.source = source
  state.status = 'ready'
  state.message = ''
  state.label = FALLBACK_LABEL
  regionOf(p)
    .then((r) => {
      if (mine === seq) state.label = shortRegion(r.sido, r.sigungu) || FALLBACK_LABEL
    })
    .catch(() => {
      // No map key or the SDK failed: keep "현재 위치". The location itself still works.
    })
}

function request() {
  if (!navigator.geolocation) {
    state.status = 'unavailable'
    state.message = '이 브라우저는 위치 확인을 지원하지 않아요.'
    return
  }
  state.status = 'asking'
  state.message = ''
  navigator.geolocation.getCurrentPosition(
    (pos) => set({ lat: pos.coords.latitude, lng: pos.coords.longitude }, 'gps'),
    (err) => {
      // A failed refresh keeps a location found earlier.
      state.status = state.coords ? 'ready' : err.code === 1 ? 'denied' : 'unavailable'
      state.message = GEO_ERRORS[err.code] ?? '현재 위치를 확인하지 못했어요.'
    },
    { timeout: 15000, maximumAge: 60000 },
  )
}

// Permissions API: https://developer.mozilla.org/en-US/docs/Web/API/Permissions/query
async function restore() {
  if (state.coords || state.status === 'asking') return
  try {
    const status = await navigator.permissions?.query({ name: 'geolocation' })
    if (status?.state === 'granted') request()
  } catch {
    // Older browsers: wait for the button.
  }
}

export function useMyLocation() {
  return {
    state: readonly(state),
    request,
    restore,
    pick: (p: LatLng) => set(p, 'map'),
    setPlace,
    /** A location found elsewhere (HospitalFinder's own GPS or map click). */
    remember: set,
  }
}

/** Tests only. */
export function resetMyLocation() {
  seq++
  Object.assign(state, { status: 'idle', coords: null, source: null, label: '', message: '' })
}
