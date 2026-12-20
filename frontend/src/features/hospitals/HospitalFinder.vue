<script setup lang="ts">
// <HospitalFinder :department="권장 진료과 코드" /> (T21 PR 4, @ley-21).
// Self-contained: location, filters, GET /api/hospitals, list and Kakao map. Ported from
// prototypes/kakao-hospital-search/public/index.html. The location is kept only in memory for
// the current search (SPEC 6): never stored, never sent anywhere but our own API and Kakao.
// It starts from, and updates, the page's shared location (myLocation.ts), so the place found on
// the home screen or picked here is not lost between screens.
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, useTemplateRef, watch } from 'vue'

import { HospitalSearchError, searchHospitals } from './api'
import { DEPARTMENTS } from './departments'
import { formatDistance, formatTime } from './format'
import HospitalCard from './HospitalCard.vue'
import { createMapView, type LatLng, type MapView } from './kakaoMap'
import { useMyLocation } from './myLocation'
import type { Hospital, HospitalSearchResponse } from './types'

// mapFirst: the page is the finder (department view); on phones the map fills the screen and a
// bottom sheet shows the hospitals. Inside the result screen the finder stays a stacked block.
const props = defineProps<{ department: string; mapFirst?: boolean }>()

const RADII = [1000, 3000, 5000, 10000]
const SEOUL_CITY_HALL: LatLng = { lat: 37.5665, lng: 126.978 } // map start only, never searched

const department = ref(props.department)
const radius = ref(3000)
const openNow = ref(false)
const night = ref(false)
const weekend = ref(false)

const location = shallowRef<LatLng | null>(null)
const locationSource = ref<'pending' | 'gps' | 'map' | 'failed'>('pending')
const locationError = ref('')
const mapError = ref('')

const result = shallowRef<HospitalSearchResponse | null>(null)
const loading = ref(false)
const searchError = ref('')
const selectedId = ref<string | null>(null)

const mapEl = useTemplateRef<HTMLElement>('mapEl')

// Phones (design 2026-12-20): the map comes first, like Kakao Map; pressing a pin raises the
// hospital's card from the bottom, and the sheet can open the whole list.
const PHONE = '(max-width: 759px)'
const phoneQuery = typeof window.matchMedia === 'function' ? window.matchMedia(PHONE) : null
const narrow = ref(phoneQuery?.matches ?? false)
const onPhoneChange = (e: MediaQueryListEvent) => (narrow.value = e.matches)
const phone = computed(() => props.mapFirst === true && narrow.value)
const sheet = ref<'peek' | 'card' | 'list'>('peek')
const selectedHospital = computed<Hospital | null>(
  () => result.value?.items.find((h) => h.hospital_id === selectedId.value) ?? null,
)
const selectedRank = computed(() => (result.value?.items.findIndex((h) => h.hospital_id === selectedId.value) ?? -1) + 1)
let map: MapView | null = null
let inFlight: AbortController | null = null

const locationMessage = computed(() => {
  if (locationSource.value === 'pending') return '현재 위치를 확인하는 중이에요.'
  if (locationSource.value === 'map') return '지도에서 고른 위치 기준으로 찾았어요. 지도를 다시 눌러 바꿀 수 있어요.'
  if (locationSource.value === 'failed') {
    return mapError.value
      ? `${locationError.value} 브라우저에서 위치 권한을 허용한 뒤 '내 위치 다시 찾기'를 눌러 주세요.`
      : `${locationError.value} 지도를 눌러 위치를 정해 주세요.`
  }
  return ''
})

const searchMeta = computed(() => {
  const r = result.value
  if (!r) return ''
  const place = [r.region.sido, r.region.sigungu].filter(Boolean).join(' ')
  return `${place} 주변 ${formatDistance(radius.value)} · ${formatTime(r.evaluated_at)} 기준 · ${r.total}곳`
})

async function search() {
  const here = location.value
  if (!here) return
  inFlight?.abort()
  const controller = new AbortController()
  inFlight = controller
  loading.value = true
  searchError.value = ''
  try {
    const res = await searchHospitals(
      {
        lat: here.lat,
        lng: here.lng,
        department: department.value,
        radius: radius.value,
        open_now: openNow.value,
        night: night.value,
        weekend: weekend.value,
      },
      controller.signal,
    )
    result.value = res
    selectedId.value = null
    sheet.value = 'peek'
    map?.setHospitals(res.items, select)
  } catch (e) {
    if ((e as Error).name === 'AbortError') return
    result.value = null
    map?.setHospitals([], select)
    searchError.value =
      e instanceof HospitalSearchError ? e.message : '병원 정보를 불러오지 못했어요. 잠시 후 다시 시도하세요.'
  } finally {
    if (inFlight === controller) loading.value = false
  }
}

const shared = useMyLocation()

function setLocation(p: LatLng, source: 'gps' | 'map', share = true) {
  location.value = p
  locationSource.value = source
  if (share) shared.remember(p, source)
  map?.setCenter(p)
  map?.setRange(p, radius.value)
  search()
}

const GEO_ERRORS: Record<number, string> = {
  1: '위치 권한이 거부되었어요.',
  2: '현재 위치를 알 수 없어요.',
  3: '위치를 확인하는 데 시간이 너무 오래 걸렸어요.',
}

function locate() {
  if (!navigator.geolocation) {
    locationSource.value = 'failed'
    locationError.value = '이 브라우저는 위치 확인을 지원하지 않아요.'
    return
  }
  locationSource.value = 'pending'
  navigator.geolocation.getCurrentPosition(
    (pos) => setLocation({ lat: pos.coords.latitude, lng: pos.coords.longitude }, 'gps'),
    (err) => {
      locationSource.value = 'failed'
      locationError.value = GEO_ERRORS[err.code] ?? '현재 위치를 확인하지 못했어요.'
    },
    { timeout: 15000, maximumAge: 60000 },
  )
}

function select(id: string) {
  selectedId.value = id
  map?.focus(id)
  sheet.value = 'card'
}

function closeSheet() {
  sheet.value = 'peek'
}

function toggleList() {
  sheet.value = sheet.value === 'list' ? 'peek' : 'list'
}

watch(
  () => props.department,
  (code) => {
    department.value = code
  },
)
watch([department, openNow, night, weekend], search)
watch(radius, (r) => {
  if (location.value) map?.setRange(location.value, r)
  search()
})

onMounted(async () => {
  phoneQuery?.addEventListener?.('change', onPhoneChange)
  const known = shared.state.coords
  if (known) setLocation({ ...known }, shared.state.source ?? 'gps', false)
  else locate()
  if (!mapEl.value) return
  try {
    map = await createMapView(mapEl.value, location.value ?? SEOUL_CITY_HALL)
    map.onMapClick((p) => setLocation(p, 'map'))
    if (location.value) {
      map.setCenter(location.value)
      map.setRange(location.value, radius.value)
    }
    if (result.value) map.setHospitals(result.value.items, select)
  } catch (e) {
    console.warn('[HospitalFinder] map unavailable:', (e as Error).message) // for developers only
    mapError.value = '지도를 불러오지 못했어요. 목록은 그대로 볼 수 있어요.'
  }
})

onBeforeUnmount(() => {
  phoneQuery?.removeEventListener?.('change', onPhoneChange)
  inFlight?.abort()
  map?.destroy()
})
</script>

<template>
  <section
    :class="['hospital-finder', { phone }]"
    data-test="hospital-finder"
    :data-department="props.department"
    aria-labelledby="finder-title"
  >
    <h3 id="finder-title" class="mp-sr-only">주변 병원</h3>
    <div class="filters" aria-label="검색 조건">
      <label class="dept">
        <span>진료과</span>
        <select v-model="department" name="department">
          <option v-for="d in DEPARTMENTS" :key="d.code" :value="d.code">{{ d.name }}</option>
        </select>
      </label>
      <fieldset class="radius">
        <legend class="mp-sr-only">반경</legend>
        <label v-for="r in RADII" :key="r" class="seg">
          <input v-model.number="radius" type="radio" name="radius" :value="r" />
          <span>{{ formatDistance(r) }}</span>
        </label>
      </fieldset>
      <label class="pill">
        <input v-model="openNow" type="checkbox" data-test="toggle-open-now" />
        <span>지금 진료 중</span>
      </label>
      <label class="pill">
        <input v-model="night" type="checkbox" data-test="toggle-night" />
        <span title="평일 20시 이후 진료">야간 진료</span>
      </label>
      <label class="pill">
        <input v-model="weekend" type="checkbox" data-test="toggle-weekend" />
        <span>주말 진료</span>
      </label>
      <button type="button" class="locate" @click="locate">
        <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
          <circle cx="12" cy="12" r="3" />
          <path d="M12 2v3M12 19v3M2 12h3M19 12h3" />
        </svg>
        내 위치 다시 찾기
      </button>
    </div>

    <p v-if="locationMessage" class="status" data-test="location-message">{{ locationMessage }}</p>
    <p v-if="mapError" class="status warn" data-test="map-error">{{ mapError }}</p>
    <template v-if="result">
      <p class="meta" data-test="search-meta">{{ searchMeta }}</p>
      <p class="notice" data-test="notice">{{ result.notice }}</p>
      <p v-if="result.department.message" class="status" data-test="department-message">
        {{ result.department.message }}
      </p>
    </template>
    <p v-if="loading" class="status">병원을 찾는 중이에요…</p>
    <p v-if="searchError" class="status warn" data-test="search-error">{{ searchError }}</p>
    <p v-if="result && !result.items.length && !loading" class="status" data-test="empty">
      조건에 맞는 병원이 없어요. 반경을 넓히거나 조건을 줄여 보세요.
    </p>

    <div class="split">
      <div class="map-box">
        <div ref="mapEl" class="map" data-test="map" />
        <p v-if="!phone && selectedHospital" class="map-label">
          <b>{{ selectedHospital.name }}</b> · {{ formatDistance(selectedHospital.distance_m) }}
        </p>

        <section v-if="phone && result && !searchError" :class="['sheet', `sheet--${sheet}`]" data-test="sheet" aria-label="병원 정보">
          <button
            type="button"
            class="handle"
            data-test="sheet-list-toggle"
            :aria-expanded="sheet === 'list'"
            @click="toggleList"
          >
            <span class="grip" aria-hidden="true" />
            <span v-if="sheet !== 'card'" class="peek">
              <span>
                <b>주변 병원 {{ result.items.length }}곳</b>
                <small>{{ sheet === 'list' ? '방문 전에 전화로 확인하세요' : '지도에서 병원을 누르면 정보가 보여요' }}</small>
              </span>
              <span>{{ sheet === 'list' ? '목록 접기 ▾' : '목록 보기 ▴' }}</span>
            </span>
            <span v-else class="mp-sr-only">목록 보기</span>
          </button>
          <div v-if="sheet === 'card' && selectedHospital" class="sheet-card" data-test="sheet-card">
            <button type="button" class="close" data-test="sheet-close" aria-label="닫기" @click="closeSheet">
              <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18" /></svg>
            </button>
            <HospitalCard :hospital="selectedHospital" :rank="selectedRank" sheet />
          </div>
          <ol v-if="sheet === 'list'" class="rows">
            <li v-for="(h, i) in result.items" :key="h.hospital_id">
              <button type="button" data-test="sheet-row" @click="select(h.hospital_id)">
                <span class="n">{{ i + 1 }}</span>
                <span class="row-name">{{ h.name }}</span>
                <span class="row-dist">{{ formatDistance(h.distance_m) }}</span>
              </button>
            </li>
          </ol>
        </section>
      </div>

      <ol v-if="!phone && result && !searchError" class="list">
        <li
          v-for="(h, i) in result.items"
          :key="h.hospital_id"
          data-test="hospital"
          :class="{ selected: h.hospital_id === selectedId }"
          @click="select(h.hospital_id)"
        >
          <HospitalCard :hospital="h" :rank="i + 1" :selected="h.hospital_id === selectedId" />
        </li>
      </ol>
    </div>
  </section>
</template>

<style scoped>
.hospital-finder {
  container-type: inline-size;
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-3);
}
.filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--mp-space-2) var(--mp-space-3);
  padding: var(--mp-space-3) var(--mp-space-4);
  border: 1px solid var(--mp-color-border);
  border-radius: 16px;
  background: var(--mp-color-surface);
}
.dept {
  display: flex;
  align-items: center;
  gap: var(--mp-space-2);
  font-size: var(--mp-font-sm);
  color: var(--mp-color-text-muted);
}
.dept select {
  min-height: 40px;
  padding: 0 var(--mp-space-3);
  border: 1px solid var(--mp-color-border);
  border-radius: var(--mp-radius-md);
  background: #fbf9f4;
  font-weight: 700;
  color: var(--mp-color-text);
}
/* Radius: radio buttons drawn as a segmented control; filters: checkboxes drawn as pills.
   The inputs stay real (keyboard, screen readers), only visually hidden. */
.radius {
  display: flex;
  gap: 2px;
  margin: 0;
  padding: 3px;
  border: none;
  border-radius: var(--mp-radius-pill);
  background: #f3f0e8;
}
.seg,
.pill {
  position: relative;
  cursor: pointer;
}
.seg input,
.pill input {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}
.seg span {
  min-height: 36px;
  padding: 0 14px;
  border-radius: var(--mp-radius-pill);
  font-size: var(--mp-font-sm);
  color: var(--mp-gray-700);
  display: flex;
  align-items: center;
}
.seg input:checked + span {
  background: var(--mp-color-surface);
  color: var(--mp-color-primary-strong);
  font-weight: 800;
  box-shadow: 0 1px 3px rgb(15 23 42 / 12%);
}
.pill > span {
  min-height: 40px;
  padding: 0 14px;
  border: 1px solid var(--mp-color-border);
  border-radius: var(--mp-radius-pill);
  background: var(--mp-color-surface);
  font-size: var(--mp-font-sm);
  color: var(--mp-gray-700);
  display: flex;
  align-items: center;
  white-space: nowrap;
}
.pill > span::before {
  content: '+';
  margin-right: 6px;
}
.pill input:checked + span {
  border-color: var(--mp-color-primary);
  background: var(--mp-color-primary-soft);
  color: var(--mp-color-primary-strong);
  font-weight: 700;
}
.pill input:checked + span::before {
  content: '✓';
}
.seg input:focus-visible + span,
.pill input:focus-visible + span {
  outline: 2px solid var(--mp-color-primary);
  outline-offset: 2px;
}
.locate {
  margin-left: auto;
  min-height: 40px;
  padding: 0 14px;
  border: 1px solid #b5d8d2;
  border-radius: var(--mp-radius-md);
  background: var(--mp-color-surface);
  color: var(--mp-color-primary-strong);
  font-size: var(--mp-font-sm);
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}
.locate svg {
  width: 16px;
  height: 16px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
}
.status,
.meta {
  margin: 0;
  font-size: var(--mp-font-sm);
  color: var(--mp-gray-700);
}
.warn {
  color: var(--mp-color-danger);
}
.notice {
  margin: 0;
  font-size: var(--mp-font-xs);
  color: var(--mp-color-text-muted);
}
/* Wide container: map on the left (stays in view while the page scrolls), cards on the right. */
.split {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--mp-space-4);
  align-items: start;
}
@container (min-width: 760px) {
  .split {
    grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr);
  }
  .map-box {
    position: sticky;
    top: var(--mp-space-4);
  }
}
.map-box {
  position: relative;
  padding: 10px;
  border: 1px solid var(--mp-color-border);
  border-radius: 16px;
  background: var(--mp-color-surface);
}
.map {
  height: 560px;
  border-radius: 12px;
  background: #eeebe3;
}
.map-label {
  position: absolute;
  left: 22px;
  bottom: 22px;
  z-index: 2;
  margin: 0;
  padding: 8px 12px;
  border-radius: var(--mp-radius-md);
  background: var(--mp-color-surface);
  font-size: var(--mp-font-xs);
  box-shadow: 0 4px 12px rgb(15 23 42 / 8%);
}
.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-3);
}
.list > li {
  cursor: pointer;
}

/* Phone: the filters scroll sideways (no scrollbar), the map fills the screen, the sheet rises. */
.phone .filters {
  flex-wrap: nowrap;
  overflow-x: auto;
  scrollbar-width: none;
  padding: 0;
  border: none;
  background: none;
  margin: 0 calc(-1 * var(--mp-space-4));
  padding: 0 var(--mp-space-4) 2px;
}
.phone .filters::-webkit-scrollbar {
  display: none;
}
.phone .filters > * {
  flex: none;
}
.phone .dept > span {
  display: none;
}
.phone .locate {
  margin-left: 0;
}
.phone .map-box {
  padding: 0;
  border: none;
  overflow: hidden;
  margin: 0 calc(-1 * var(--mp-space-4));
  border-radius: 0;
}
.phone .map {
  height: max(420px, calc(100dvh - 200px));
  border-radius: 0;
}
.sheet {
  /* Pinned to the bottom of the screen, like Kakao Map, whatever the page scroll. */
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 20;
  max-height: 75dvh;
  display: flex;
  flex-direction: column;
  border-radius: 20px 20px 0 0;
  background: var(--mp-color-surface);
  box-shadow: 0 -8px 24px rgb(15 23 42 / 14%);
}
.handle {
  text-align: left;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 6px;
  padding: 8px var(--mp-space-4) var(--mp-space-3);
  border: none;
  background: none;
  color: inherit;
  cursor: pointer;
}
.sheet--card .handle {
  padding-bottom: 0;
}
.grip {
  align-self: center;
  width: 40px;
  height: 5px;
  border-radius: var(--mp-radius-pill);
  background: #d6cfc2;
}
.peek {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  font-size: var(--mp-font-sm);
  color: var(--mp-color-primary);
  font-weight: 700;
}
.peek b {
  display: block;
  font-size: var(--mp-font-md);
  color: var(--mp-color-text);
}
.peek small {
  font-size: var(--mp-font-xs);
  font-weight: 400;
  color: var(--mp-color-text-muted);
}
/* Phone: only the map between the filters and the sheet; the long notice is in the sheet's place. */
.phone {
  /* A size container is the containing block of fixed children: switch it off so the sheet
     is pinned to the screen, not to this section. */
  container-type: normal;
  padding-bottom: 96px;
}
.phone .notice,
.phone .meta {
  display: none;
}
.sheet-card {
  position: relative;
  padding: var(--mp-space-2) var(--mp-space-4) var(--mp-space-4);
}
.close {
  position: absolute;
  top: 0;
  right: var(--mp-space-3);
  z-index: 1;
  width: 36px;
  height: 36px;
  border: none;
  border-radius: var(--mp-radius-pill);
  background: #f3f0e8;
  color: var(--mp-gray-700);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.close svg {
  width: 16px;
  height: 16px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2.4;
  stroke-linecap: round;
}
.sheet-card :deep(.dist) {
  margin-right: 44px;
}
.rows {
  list-style: none;
  margin: 0;
  padding: 0 var(--mp-space-3) var(--mp-space-3);
  overflow-y: auto;
}
.rows button {
  width: 100%;
  min-height: var(--mp-touch-min);
  padding: var(--mp-space-3) var(--mp-space-2);
  border: none;
  border-bottom: 1px solid #f1ede4;
  background: none;
  color: inherit;
  display: flex;
  align-items: center;
  gap: var(--mp-space-3);
  text-align: left;
  cursor: pointer;
}
.n {
  flex: none;
  width: 24px;
  height: 24px;
  border-radius: var(--mp-radius-pill);
  background: var(--mp-color-primary-soft);
  color: var(--mp-color-primary-strong);
  font-size: 12px;
  font-weight: 800;
  display: flex;
  align-items: center;
  justify-content: center;
}
.row-name {
  flex: 1;
  font-weight: 700;
}
.row-dist {
  font-size: var(--mp-font-sm);
  font-weight: 700;
  color: var(--mp-color-primary-strong);
}
</style>
