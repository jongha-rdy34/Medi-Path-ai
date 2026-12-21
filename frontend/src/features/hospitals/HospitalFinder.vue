<script setup lang="ts">
// <HospitalFinder :department="진료과 코드" department-name="내과" /> (T21, @ley-21).
// Design 2026-12-21 (after e-gen): one box with a location bar (where the search is centred, set by
// GPS or by a typed address), a filter row, and the map with the list beside it. The department is
// the page's (its title says it), so the finder has no department picker of its own.
// Self-contained: location, filters, GET /api/hospitals, list and Kakao map. Ported from
// prototypes/kakao-hospital-search/public/index.html. The location is kept only in memory for
// the current search (SPEC 6): never stored, never sent anywhere but our own API and Kakao.
// It starts from, and updates, the page's shared location (myLocation.ts), so the place found on
// the home screen or picked here is not lost between screens.
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, useTemplateRef, watch } from 'vue'

import { HospitalSearchError, searchHospitals } from './api'
import { formatDistance, formatTime } from './format'
import HospitalCard from './HospitalCard.vue'
import { createMapView, findPlace, type LatLng, type MapView } from './kakaoMap'
import { useMyLocation } from './myLocation'
import type { Hospital, HospitalSearchResponse } from './types'

const props = defineProps<{ department: string; departmentName?: string }>()

const RADII = [1000, 3000, 5000, 10000]
const SEOUL_CITY_HALL: LatLng = { lat: 37.5665, lng: 126.978 } // map start only, never searched

const radius = ref(3000)
const openNow = ref(false)
const night = ref(false)
const weekend = ref(false)

const location = shallowRef<LatLng | null>(null)
const locationSource = ref<'pending' | 'gps' | 'map' | 'address' | 'failed'>('pending')
const placeQuery = ref('')
const placeMessage = ref('')
const placeBusy = ref(false)
const sort = ref<'distance' | 'open'>('distance')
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
const phone = computed(() => narrow.value)
const sheet = ref<'peek' | 'card' | 'list'>('peek')
// "진료 중 먼저": open now first, then the API's distance order (a stable sort keeps it).
const items = computed<Hospital[]>(() => {
  const list = result.value?.items ?? []
  if (sort.value === 'distance') return list
  const rank = (h: Hospital) => (h.is_open_now === true ? 0 : h.is_open_now === null ? 1 : 2)
  return [...list].sort((a, b) => rank(a) - rank(b))
})
const selectedHospital = computed<Hospital | null>(
  () => items.value.find((h) => h.hospital_id === selectedId.value) ?? null,
)
const selectedRank = computed(() => items.value.findIndex((h) => h.hospital_id === selectedId.value) + 1)
const deptName = computed(() => props.departmentName ?? '병원')

const SOURCE_LABEL = { gps: '현재 위치', map: '지도에서 고른 위치', address: '직접 설정', pending: '확인 중', failed: '위치 없음' }
const placeLabel = computed(() => {
  if (location.value && shared.state.label) return shared.state.label
  if (locationSource.value === 'pending') return '현재 위치를 확인하는 중이에요'
  if (!location.value) return '위치를 정해 주세요'
  return '고른 위치'
})
const shared = useMyLocation()
let map: MapView | null = null
let inFlight: AbortController | null = null

const locationMessage = computed(() => {
  if (locationSource.value === 'failed') {
    return mapError.value
      ? `${locationError.value} 위에 주소를 입력하거나, 위치 권한을 허용한 뒤 '현재 위치'를 눌러 주세요.`
      : `${locationError.value} 위에 주소를 입력하거나 지도를 눌러 위치를 정해 주세요.`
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
        department: props.department,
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
    map?.setHospitals(items.value, select)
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

function setLocation(p: LatLng, source: 'gps' | 'map' | 'address', share = true) {
  location.value = p
  locationSource.value = source
  if (share && source !== 'address') shared.remember(p, source)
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

// Location bar: a typed address or place name moves the search there (Kakao finds it).
async function setPlace() {
  const q = placeQuery.value.trim()
  if (!q || placeBusy.value) return
  placeBusy.value = true
  placeMessage.value = ''
  try {
    const found = await findPlace(q)
    if (!found) {
      placeMessage.value = `'${q}'을(를) 찾지 못했어요. 도로명 주소나 건물 이름으로 다시 입력해 보세요.`
      return
    }
    shared.setPlace(found.location, found.label)
    placeQuery.value = ''
    setLocation(found.location, 'address', false)
  } catch {
    placeMessage.value = '주소를 찾을 수 없어요(지도 서비스 연결 안 됨). 현재 위치나 지도를 이용해 주세요.'
  } finally {
    placeBusy.value = false
  }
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

watch([() => props.department, openNow, night, weekend], search)
watch(sort, () => {
  map?.setHospitals(items.value, select)
  if (selectedId.value) map?.focus(selectedId.value)
})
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
    if (result.value) map.setHospitals(items.value, select)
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
    :aria-label="`${deptName} 주변 병원 찾기`"
  >
    <div class="location-bar" data-test="location-bar">
      <span class="pin" aria-hidden="true">
        <svg viewBox="0 0 24 24"><path d="M12 21s7-6.2 7-12a7 7 0 1 0-14 0c0 5.8 7 12 7 12z" /><circle cx="12" cy="9" r="2.5" /></svg>
      </span>
      <div class="where">
        <span class="where-label">기준 위치 · {{ SOURCE_LABEL[locationSource] }}</span>
        <strong class="where-name">{{ placeLabel }}</strong>
        <span v-if="!phone" class="where-hint">
          실제 위치와 다르면 주소나 건물 이름으로 다시 설정하세요. 위치는 검색에만 쓰고 저장하지 않아요.
        </span>
      </div>
      <form class="place-form" data-test="place-form" @submit.prevent="setPlace">
        <label class="mp-sr-only" for="place-input">주소나 건물 이름</label>
        <input
          id="place-input"
          v-model="placeQuery"
          data-test="place-input"
          type="search"
          placeholder="예: 을지로 245, 서울역"
          autocomplete="off"
        />
        <button type="submit" class="ghost" :disabled="placeBusy">이 주소로 설정</button>
        <button type="button" class="solid" data-test="use-gps" @click="locate">
          <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
            <circle cx="12" cy="12" r="3" /><path d="M12 2v3M12 19v3M2 12h3M19 12h3" />
          </svg>
          현재 위치
        </button>
      </form>
      <p v-if="placeMessage" class="place-message" role="status" data-test="place-message">{{ placeMessage }}</p>
    </div>

    <div class="filters" aria-label="검색 조건">
      <fieldset class="radius">
        <legend class="mp-sr-only">반경</legend>
        <label v-for="r in RADII" :key="r" class="seg">
          <input v-model.number="radius" type="radio" name="radius" :value="r" />
          <span>{{ formatDistance(r) }}</span>
        </label>
      </fieldset>
      <label class="pill">
        <input v-model="openNow" type="checkbox" data-test="toggle-open-now" />
        <span>현재 진료 가능</span>
      </label>
      <label class="pill">
        <input v-model="night" type="checkbox" data-test="toggle-night" />
        <span title="평일 20시 이후 진료">야간 진료</span>
      </label>
      <label class="pill">
        <input v-model="weekend" type="checkbox" data-test="toggle-weekend" />
        <span>주말 진료</span>
      </label>
      <label class="sort">
        <span>정렬</span>
        <select v-model="sort" name="sort">
          <option value="distance">거리순</option>
          <option value="open">진료 중 먼저</option>
        </select>
      </label>
    </div>

    <div v-if="locationMessage || mapError || searchError || result?.department.message" class="messages">
      <p v-if="locationMessage" class="status" data-test="location-message">{{ locationMessage }}</p>
      <p v-if="mapError" class="status warn" data-test="map-error">{{ mapError }}</p>
      <p v-if="searchError" class="status warn" data-test="search-error">{{ searchError }}</p>
      <p v-if="result?.department.message" class="status" data-test="department-message">
        {{ result.department.message }}
      </p>
    </div>

    <div class="body">
      <div class="map-box">
        <div ref="mapEl" class="map" data-test="map" />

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
                <b>{{ deptName }} {{ items.length }}곳</b>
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
            <li v-for="(h, i) in items" :key="h.hospital_id">
              <button type="button" data-test="sheet-row" @click="select(h.hospital_id)">
                <span class="n">{{ i + 1 }}</span>
                <span class="row-name">{{ h.name }}</span>
                <span class="row-dist">{{ formatDistance(h.distance_m) }}</span>
              </button>
            </li>
          </ol>
        </section>
      </div>

      <div v-if="!phone" class="list-box">
        <div class="list-head">
          <b>{{ deptName }} {{ result ? `${result.total}곳` : '' }}</b>
          <span v-if="result" class="meta" data-test="search-meta">{{ searchMeta }}</span>
        </div>
        <p v-if="loading" class="status pad">병원을 찾는 중이에요…</p>
        <p v-if="result && !items.length && !loading" class="status pad" data-test="empty">
          조건에 맞는 병원이 없어요. 반경을 넓히거나 조건을 줄여 보세요.
        </p>
        <ol v-if="result && !searchError" class="list">
          <li
            v-for="(h, i) in items"
            :key="h.hospital_id"
            data-test="hospital"
            :class="{ selected: h.hospital_id === selectedId }"
            @click="select(h.hospital_id)"
          >
            <HospitalCard :hospital="h" :rank="i + 1" :selected="h.hospital_id === selectedId" />
          </li>
        </ol>
      </div>
    </div>

    <p v-if="result" class="notice" data-test="notice">{{ result.notice }}</p>
  </section>
</template>

<style scoped>
.hospital-finder {
  border: 1px solid var(--mp-color-border);
  border-radius: 18px;
  background: var(--mp-color-surface);
  overflow: hidden;
  box-shadow: 0 6px 20px rgb(15 23 42 / 5%);
}
.location-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--mp-space-3) var(--mp-space-4);
  padding: var(--mp-space-4) var(--mp-space-5);
  border-bottom: 1px solid #efeae0;
}
.pin {
  flex: none;
  width: 48px;
  height: 48px;
  border-radius: 14px;
  background: var(--mp-color-primary-soft);
  color: var(--mp-color-primary);
  display: flex;
  align-items: center;
  justify-content: center;
}
.pin svg {
  width: 24px;
  height: 24px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
}
.where {
  flex: 1 1 260px;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.where-label {
  font-size: 12px;
  font-weight: 700;
  color: var(--mp-color-text-muted);
}
.where-name {
  font-size: 20px;
  font-weight: 800;
  color: var(--mp-color-primary-strong);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.where-hint {
  font-size: var(--mp-font-xs);
  color: var(--mp-color-text-muted);
}
.place-form {
  display: flex;
  flex-wrap: wrap;
  gap: var(--mp-space-2);
}
.place-form input {
  width: 220px;
  min-height: 42px;
  padding: 0 var(--mp-space-3);
  border: 1px solid var(--mp-color-border);
  border-radius: var(--mp-radius-md);
  background: #fbf9f4;
  font-size: var(--mp-font-sm);
}
.ghost,
.solid {
  min-height: 42px;
  padding: 0 14px;
  border-radius: var(--mp-radius-md);
  font-size: var(--mp-font-sm);
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}
.ghost {
  border: 1px solid #b5d8d2;
  background: var(--mp-color-surface);
  color: var(--mp-color-primary-strong);
}
.solid {
  border: none;
  background: var(--mp-color-primary);
  color: var(--mp-color-on-primary);
}
.solid svg {
  width: 16px;
  height: 16px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
}
.place-message {
  flex-basis: 100%;
  margin: 0;
  font-size: var(--mp-font-sm);
  color: var(--mp-color-danger);
}
.filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--mp-space-2) var(--mp-space-3);
  padding: var(--mp-space-3) var(--mp-space-5);
  background: #fbf9f4;
  border-bottom: 1px solid #efeae0;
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
  background: #f0ece3;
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
  min-height: 34px;
  padding: 0 12px;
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
  min-height: 38px;
  padding: 0 12px;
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
.sort {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: var(--mp-space-2);
  font-size: var(--mp-font-sm);
  color: var(--mp-color-text-muted);
}
.sort select {
  min-height: 38px;
  padding: 0 var(--mp-space-2);
  border: 1px solid var(--mp-color-border);
  border-radius: var(--mp-radius-md);
  background: var(--mp-color-surface);
  color: var(--mp-color-text);
}
.messages {
  padding: var(--mp-space-2) var(--mp-space-5);
  border-bottom: 1px solid #efeae0;
}
.status {
  margin: 0;
  font-size: var(--mp-font-sm);
  color: var(--mp-gray-700);
}
.status.pad {
  padding: var(--mp-space-3) var(--mp-space-4);
}
.warn {
  color: var(--mp-color-danger);
}
/* Map and list side by side in one box; the list scrolls inside it. */
.body {
  display: flex;
  height: 600px;
}
.map-box {
  position: relative;
  flex: 1 1 auto;
  min-width: 0;
  background: #eeebe3;
}
.map {
  position: absolute;
  inset: 0;
}
.list-box {
  flex: 0 0 400px;
  display: flex;
  flex-direction: column;
  min-height: 0;
  border-left: 1px solid #efeae0;
}
.list-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: var(--mp-space-2);
  padding: var(--mp-space-3) var(--mp-space-4);
  border-bottom: 1px solid #efeae0;
}
.list-head b {
  font-size: var(--mp-font-md);
}
.meta {
  font-size: 12px;
  color: var(--mp-color-text-muted);
  text-align: right;
}
.list {
  list-style: none;
  margin: 0;
  padding: 0;
  overflow-y: auto;
  flex: 1;
}
.list > li {
  cursor: pointer;
  border-bottom: 1px solid #f1ede4;
}
.list > li.selected {
  background: #f1f8f6;
  box-shadow: inset 3px 0 0 var(--mp-color-primary);
}
.list :deep(.hospital-card) {
  border: none;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}
.notice {
  margin: 0;
  padding: var(--mp-space-3) var(--mp-space-5);
  border-top: 1px solid #efeae0;
  font-size: 12px;
  color: var(--mp-color-text-muted);
}
@media (max-width: 1023px) {
  .list-box {
    flex-basis: 340px;
  }
}

/* Phone: map first; pressing a pin raises the hospital's card from the bottom of the map box. */
.phone .location-bar {
  flex-wrap: wrap;
  padding: var(--mp-space-3);
  gap: var(--mp-space-2);
}
.phone .pin {
  width: 34px;
  height: 34px;
  border-radius: 10px;
}
.phone .pin svg {
  width: 18px;
  height: 18px;
}
.phone .where {
  flex-basis: calc(100% - 50px);
}
.phone .where-name {
  font-size: var(--mp-font-md);
}
.phone .place-form {
  flex-basis: 100%;
  flex-wrap: nowrap;
}
.phone .place-form input {
  flex: 1;
  width: auto;
  min-width: 0;
}
.phone .ghost {
  display: none;
}
.phone .filters {
  flex-wrap: nowrap;
  overflow-x: auto;
  scrollbar-width: none;
  padding: var(--mp-space-2) var(--mp-space-3);
}
.phone .filters::-webkit-scrollbar {
  display: none;
}
.phone .filters > * {
  flex: none;
}
.phone .sort {
  margin-left: 0;
}
.phone .sort > span {
  display: none;
}
.phone .body {
  height: 520px;
}
.sheet {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 3;
  max-height: 80%;
  display: flex;
  flex-direction: column;
  border-radius: 20px 20px 0 0;
  background: var(--mp-color-surface);
  box-shadow: 0 -8px 24px rgb(15 23 42 / 14%);
}
.handle {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 6px;
  padding: 8px var(--mp-space-4) var(--mp-space-3);
  border: none;
  background: none;
  color: inherit;
  text-align: left;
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
  align-items: center;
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
.sheet-card {
  position: relative;
  padding: var(--mp-space-2) var(--mp-space-4) var(--mp-space-4);
  overflow-y: auto;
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
.phone .notice {
  display: none;
}
</style>
