<script setup lang="ts">
// Nearby emergency rooms with realtime beds (T60, @ley-21). Shown on an emergency result under
// the 119 banner. Data: GET /api/emergency-rooms (contract 0.8.1): the Kafka/Flink table, or,
// when the table is empty (production, #73), the public API asked directly by the backend.
// Design 2026-12-21: the same box as the hospital finder (location bar, filters with a sort, the
// map with the list beside it; on a phone the map with a sheet), in red, with pins coloured by
// bed status. The position is only used for this search; it is kept in memory, never stored.
// Before asking for the location we check that the source answers with a fixed point (0, 0): it
// answers an empty 200 when it works, 503 emergency_source_unavailable when it cannot. On 503 the
// box hides itself (the 119 banner above stays).
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, useTemplateRef, watch } from 'vue'

import { HospitalSearchError, searchEmergencyRooms } from './api'
import { BED_COLORS, BED_LABELS, bedBox, bedTone, filterRooms, sortRooms, type BedTone, type ErSort } from './emergency'
import ErRoomCard from './ErRoomCard.vue'
import { formatDistance, formatTime } from './format'
import { createMapView, findPlace, type LatLng, type MapView } from './kakaoMap'
import { useMyLocation } from './myLocation'
import type { EmergencyRoom, EmergencyRoomSearchResponse } from './types'

/** 'hidden': the source cannot be shown (503), so a page that is only this box can say so. */
const emit = defineEmits<{ hidden: [] }>()

const RADII = [5000, 10000, 20000]
const LIMIT = 30 // filters and the beds sort work on what came back, so ask for more than we show at once
const CALL_119 = '위급하면 바로 119에 전화하세요.'
const UNAVAILABLE = 'emergency_source_unavailable'
const GEO_ERRORS: Record<number, string> = {
  1: '위치 권한이 거부되어 가까운 응급실을 찾을 수 없어요.',
  2: '현재 위치를 알 수 없어 가까운 응급실을 찾을 수 없어요.',
  3: '위치를 확인하는 데 시간이 너무 오래 걸렸어요.',
}
const SOURCE_LABEL = {
  gps: '현재 위치',
  map: '지도에서 고른 위치',
  address: '직접 설정',
  pending: '확인 중',
  failed: '위치 없음',
}
const LEGEND: BedTone[] = ['available', 'crowded', 'full', 'overcrowded', 'unknown']

const state = ref<'checking' | 'hidden' | 'ready'>('checking')
const location = shallowRef<LatLng | null>(null)
const locationSource = ref<'pending' | 'gps' | 'map' | 'address' | 'failed'>('pending')
const locationError = ref('')
const editing = ref(false)
const placeQuery = ref('')
const placeMessage = ref('')
const placeBusy = ref(false)

const radius = ref(10000)
const bedsOnly = ref(false)
const pediatric = ref(false)
const sort = ref<ErSort>('distance')

const data = shallowRef<EmergencyRoomSearchResponse | null>(null)
const loading = ref(false)
const searchError = ref('')
const mapError = ref('')
const selectedId = ref<string | null>(null)

const mapEl = useTemplateRef<HTMLElement>('mapEl')
const PHONE = '(max-width: 759px)'
const phoneQuery = typeof window.matchMedia === 'function' ? window.matchMedia(PHONE) : null
const phone = ref(phoneQuery?.matches ?? false)
const onPhoneChange = (e: MediaQueryListEvent) => (phone.value = e.matches)
const sheet = ref<'peek' | 'card' | 'list'>('peek')

const shared = useMyLocation()
let map: MapView | null = null
let inFlight: AbortController | null = null

const items = computed<EmergencyRoom[]>(() =>
  sortRooms(filterRooms(data.value?.items ?? [], { bedsOnly: bedsOnly.value, pediatric: pediatric.value }), sort.value),
)
const selected = computed(() => items.value.find((r) => r.emergency_room_id === selectedId.value) ?? null)
const selectedRank = computed(() => items.value.findIndex((r) => r.emergency_room_id === selectedId.value) + 1)
const collectedAt = computed(() => (data.value ? formatTime(data.value.collected_at) : ''))
const placeLabel = computed(() => {
  if (location.value && shared.state.label) return shared.state.label
  if (locationSource.value === 'pending') return '현재 위치를 확인하는 중이에요'
  if (!location.value) return '위치를 정해 주세요'
  return '고른 위치'
})
const errorText = computed(() => locationError.value || searchError.value)

function emptyText(): string {
  if (bedsOnly.value || pediatric.value)
    return `조건에 맞는 응급실이 없어요. 조건을 줄이거나 반경을 넓혀 보세요. ${CALL_119}`
  return `${formatDistance(radius.value)} 안에서 응급실을 찾지 못했어요. 반경을 넓혀 보세요. ${CALL_119}`
}

function hide() {
  state.value = 'hidden'
  emit('hidden')
}

function drawPins() {
  map?.setPlaces(
    items.value.map((r) => ({
      id: r.emergency_room_id,
      name: r.name,
      location: r.location,
      color: BED_COLORS[bedTone(r)],
    })),
    select,
  )
}

/** After every search, sort or filter: the first room is the one shown (the phone sheet's card). */
function showFirst() {
  drawPins()
  selectedId.value = items.value[0]?.emergency_room_id ?? null
  sheet.value = selectedId.value ? 'card' : 'peek'
}

async function search() {
  const here = location.value
  if (!here) return
  inFlight?.abort()
  const controller = new AbortController()
  inFlight = controller
  loading.value = true
  searchError.value = ''
  try {
    data.value = await searchEmergencyRooms(
      { lat: here.lat, lng: here.lng, radius: radius.value, limit: LIMIT },
      controller.signal,
    )
    showFirst()
  } catch (e) {
    if ((e as Error).name === 'AbortError') return
    if (e instanceof HospitalSearchError && e.code === UNAVAILABLE) {
      hide()
      return
    }
    data.value = null
    drawPins()
    searchError.value = e instanceof HospitalSearchError ? e.message : `응급실 정보를 불러오지 못했어요. ${CALL_119}`
  } finally {
    if (inFlight === controller) loading.value = false
  }
}

function setLocation(p: LatLng, source: 'gps' | 'map' | 'address', share = true) {
  location.value = p
  locationSource.value = source
  locationError.value = ''
  editing.value = false
  if (share && source !== 'address') shared.remember(p, source)
  map?.setCenter(p)
  map?.setRange(p, radius.value)
  search()
}

function locate() {
  locationError.value = ''
  searchError.value = ''
  if (!navigator.geolocation) {
    locationSource.value = 'failed'
    locationError.value = `이 브라우저는 위치 확인을 지원하지 않아요. ${CALL_119}`
    editing.value = true
    return
  }
  locationSource.value = 'pending'
  navigator.geolocation.getCurrentPosition(
    (pos) => setLocation({ lat: pos.coords.latitude, lng: pos.coords.longitude }, 'gps'),
    (err) => {
      locationSource.value = location.value ? (shared.state.source ?? 'gps') : 'failed'
      locationError.value = `${GEO_ERRORS[err.code] ?? '현재 위치를 확인하지 못했어요.'} ${CALL_119}`
      editing.value = true
    },
    { timeout: 15000, maximumAge: 60000 },
  )
}

function retry() {
  if (location.value && !locationError.value) search()
  else locate()
}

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
    placeMessage.value = '주소를 찾을 수 없어요(지도 서비스 연결 안 됨). 현재 위치를 이용해 주세요.'
  } finally {
    placeBusy.value = false
  }
}

function select(id: string) {
  selectedId.value = id
  map?.focus(id)
  sheet.value = 'card'
}

function toggleList() {
  sheet.value = sheet.value === 'list' ? (selectedId.value ? 'card' : 'peek') : 'list'
}

/** True when the server has collected ER data. Uses a fixed point, never the user's position. */
async function hasData(): Promise<boolean> {
  try {
    await searchEmergencyRooms({ lat: 0, lng: 0, limit: 1 })
    return true
  } catch (e) {
    return !(e instanceof HospitalSearchError && e.code === UNAVAILABLE)
  }
}

async function startMap() {
  if (!mapEl.value) return
  try {
    map = await createMapView(mapEl.value, location.value ?? { lat: 37.5665, lng: 126.978 })
    map.onMapClick((p) => setLocation(p, 'map'))
    if (location.value) {
      map.setCenter(location.value)
      map.setRange(location.value, radius.value)
    }
    if (data.value) drawPins()
  } catch (e) {
    console.warn('[NearbyEmergencyRooms] map unavailable:', (e as Error).message) // for developers only
    mapError.value = '지도를 불러오지 못했어요. 목록은 그대로 볼 수 있어요.'
  }
}

watch([bedsOnly, pediatric, sort], showFirst)
watch(radius, (r) => {
  if (location.value) map?.setRange(location.value, r)
  search()
})

onMounted(async () => {
  phoneQuery?.addEventListener?.('change', onPhoneChange)
  if (!(await hasData())) {
    hide()
    return
  }
  state.value = 'ready'
  const known = shared.state.coords
  if (known) setLocation({ ...known }, shared.state.source ?? 'gps', false)
  else locate()
  await nextTick()
  await startMap()
})

onBeforeUnmount(() => {
  phoneQuery?.removeEventListener?.('change', onPhoneChange)
  inFlight?.abort()
  map?.destroy()
})
</script>

<template>
  <section v-if="state === 'ready'" class="nearby-er" aria-labelledby="er-title" data-test="nearby-er">
    <h2 id="er-title" class="er-heading">가까운 응급실</h2>
    <div :class="['er-finder', { phone }]">
      <div class="location-bar" data-test="er-location-bar">
        <span class="icon" aria-hidden="true">
          <svg viewBox="0 0 24 24">
            <path d="M3 21h18M5 21V8l7-4 7 4v13M10 21v-5h4v5M12 8v4M10 10h4" />
          </svg>
        </span>
        <div class="where">
          <span class="where-label">기준 위치 · {{ SOURCE_LABEL[locationSource] }}</span>
          <strong class="where-name">{{ placeLabel }}</strong>
          <p v-if="data" class="where-hint" data-test="er-notice">{{ data.notice }}</p>
        </div>
        <div class="bar-actions">
          <a class="call119" href="tel:119" data-test="er-119">
            <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
              <path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2" />
            </svg>
            119 전화
          </a>
          <button
            type="button"
            class="ghost"
            :aria-expanded="editing"
            data-test="er-change-location"
            @click="editing = !editing"
          >
            위치 변경
          </button>
        </div>
        <form v-if="editing" class="place-form" data-test="er-place-form" @submit.prevent="setPlace">
          <label class="mp-sr-only" for="er-place-input">주소나 건물 이름</label>
          <input
            id="er-place-input"
            v-model="placeQuery"
            data-test="er-place-input"
            type="search"
            placeholder="예: 을지로 245, 서울역"
            autocomplete="off"
          />
          <button type="submit" class="ghost" :disabled="placeBusy">이 주소로 설정</button>
          <button type="button" class="solid" data-test="er-use-gps" @click="locate">현재 위치</button>
        </form>
        <p v-if="placeMessage" class="place-message" role="status" data-test="er-place-message">
          {{ placeMessage }}
        </p>
      </div>

      <div class="filters" aria-label="검색 조건">
        <fieldset class="radius">
          <legend class="mp-sr-only">반경</legend>
          <label v-for="r in RADII" :key="r" class="seg">
            <input v-model.number="radius" type="radio" name="er-radius" :value="r" />
            <span>{{ formatDistance(r) }}</span>
          </label>
        </fieldset>
        <label class="pill">
          <input v-model="bedsOnly" type="checkbox" data-test="er-beds-only" />
          <span>병상 있는 곳만</span>
        </label>
        <label class="pill">
          <input v-model="pediatric" type="checkbox" data-test="er-pediatric" />
          <span>소아 병상</span>
        </label>
        <label class="sort">
          <span>정렬</span>
          <select v-model="sort" name="er-sort" data-test="er-sort">
            <option value="distance">거리순</option>
            <option value="beds">병상순</option>
          </select>
        </label>
      </div>

      <div v-if="errorText || mapError || data?.stale" class="messages">
        <div v-if="errorText" class="error" role="alert" data-test="er-error">
          <p>{{ errorText }}</p>
          <button type="button" class="ghost" data-test="er-retry" @click="retry">다시 시도</button>
        </div>
        <p v-if="data?.stale" class="warn" data-test="er-stale">
          병상 정보가 한동안 갱신되지 않았어요. 실제와 다를 수 있으니 꼭 전화로 확인하세요.
        </p>
        <p v-if="mapError" class="warn" data-test="er-map-error">{{ mapError }}</p>
      </div>

      <div class="body">
        <div class="map-box">
          <div ref="mapEl" class="map" data-test="er-map" />
          <ul class="legend" aria-label="핀 색 안내">
            <li v-for="s in LEGEND" :key="s"><span :style="{ background: BED_COLORS[s] }" />{{ BED_LABELS[s] }}</li>
          </ul>

          <section
            v-if="phone && data"
            :class="['sheet', `sheet--${sheet}`]"
            data-test="er-sheet"
            aria-label="응급실 정보"
          >
            <button
              type="button"
              class="handle"
              data-test="er-sheet-toggle"
              :aria-expanded="sheet === 'list'"
              @click="toggleList"
            >
              <span class="grip" aria-hidden="true" />
              <span class="peek">
                <b>응급실 {{ items.length }}곳</b>
                <span>{{ sheet === 'list' ? '목록 접기 ▾' : '목록 보기 ▴' }}</span>
              </span>
            </button>
            <div v-if="sheet === 'card' && selected" class="sheet-card" data-test="er-sheet-card">
              <ErRoomCard :room="selected" :rank="selectedRank" in-sheet />
            </div>
            <ol v-if="sheet === 'list'" class="rows">
              <li v-for="(r, i) in items" :key="r.emergency_room_id">
                <button type="button" data-test="er-sheet-row" @click="select(r.emergency_room_id)">
                  <span class="n" :style="{ background: BED_COLORS[bedTone(r)] }">{{ i + 1 }}</span>
                  <span class="row-name">{{ r.name }}</span>
                  <span class="row-beds">{{ bedBox(r).label }} {{ bedBox(r).count }}</span>
                </button>
              </li>
            </ol>
            <p v-if="!items.length" class="pad" data-test="er-empty">{{ emptyText() }}</p>
          </section>
        </div>

        <div v-if="!phone" class="list-box">
          <div class="list-head">
            <b>응급실 {{ data ? `${items.length}곳` : '' }}</b>
            <span v-if="data" class="meta">반경 {{ formatDistance(radius) }} · {{ collectedAt }} 기준</span>
          </div>
          <p v-if="loading || locationSource === 'pending'" class="pad" aria-live="polite">
            {{ locationSource === 'pending' ? '현재 위치를 확인하고 있어요…' : '가까운 응급실을 찾고 있어요…' }}
          </p>
          <p v-else-if="data && !items.length" class="pad" data-test="er-empty">
            {{ emptyText() }}
          </p>
          <ol v-if="data" class="list">
            <li
              v-for="(r, i) in items"
              :key="r.emergency_room_id"
              :class="{ selected: r.emergency_room_id === selectedId }"
              @click="select(r.emergency_room_id)"
            >
              <ErRoomCard :room="r" :rank="i + 1" :selected="r.emergency_room_id === selectedId" />
            </li>
          </ol>
        </div>
      </div>

      <p class="source">
        응급실 병상 정보: 국립중앙의료원(공공데이터). 병원이 입력한 시각 기준이며, 응급 상황에서는 먼저
        <a href="tel:119">119</a>에 전화하세요.
      </p>
    </div>
  </section>
</template>

<style scoped>
.nearby-er {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-3);
}
.er-heading {
  margin: 0;
  font-size: var(--mp-font-xl);
  font-weight: 800;
}
.er-finder {
  border: 1px solid #f3c9c4;
  border-radius: 18px;
  background: var(--mp-color-surface);
  overflow: hidden;
  box-shadow: 0 6px 20px rgb(185 28 28 / 6%);
}
.location-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--mp-space-3) var(--mp-space-4);
  padding: var(--mp-space-4) var(--mp-space-5);
  border-bottom: 1px solid #f5e3e0;
  background: #fff8f7;
}
.icon {
  flex: none;
  width: 48px;
  height: 48px;
  border-radius: 14px;
  background: #fde2df;
  color: #b91c1c;
  display: flex;
  align-items: center;
  justify-content: center;
}
.icon svg,
.call119 svg {
  width: 24px;
  height: 24px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.where {
  flex: 1 1 260px;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.where-label {
  margin: 0;
  font-size: 12px;
  font-weight: 700;
  color: #9f1c1c;
}
.where-name {
  font-size: 20px;
  font-weight: 800;
  color: #7f1d1d;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.where-hint {
  margin: 2px 0 0;
  font-size: var(--mp-font-xs);
  color: #7c5a57;
}
.bar-actions {
  display: flex;
  gap: var(--mp-space-2);
}
.call119,
.ghost,
.solid {
  min-height: 44px;
  padding: 0 14px;
  border-radius: 12px;
  font-size: var(--mp-font-sm);
  font-weight: 800;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  text-decoration: none;
}
.call119 {
  background: var(--mp-color-danger);
  color: var(--mp-color-on-danger);
}
.call119 svg {
  width: 16px;
  height: 16px;
}
.ghost {
  border: 1px solid #f3c9c4;
  background: var(--mp-color-surface);
  color: #9f1c1c;
}
.solid {
  border: none;
  background: #9f1c1c;
  color: #fff;
}
.place-form {
  flex-basis: 100%;
  display: flex;
  gap: var(--mp-space-2);
}
.place-form input {
  flex: 1;
  min-width: 0;
  max-width: 360px;
  min-height: 44px;
  padding: 0 var(--mp-space-3);
  border: 1px solid var(--mp-color-border);
  border-radius: var(--mp-radius-md);
  background: #fff;
  font-size: var(--mp-font-sm);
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
  color: #7f1d1d;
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
  border-color: #b91c1c;
  background: #fef2f2;
  color: #7f1d1d;
  font-weight: 700;
}
.pill input:checked + span::before {
  content: '✓';
}
.seg input:focus-visible + span,
.pill input:focus-visible + span {
  outline: 2px solid #b91c1c;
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
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-2);
  padding: var(--mp-space-3) var(--mp-space-5);
  border-bottom: 1px solid #efeae0;
}
.error {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--mp-space-3);
}
.error p,
.warn {
  margin: 0;
  font-size: var(--mp-font-sm);
  color: var(--mp-color-danger);
}
.body {
  display: flex;
  height: 560px;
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
.legend {
  position: absolute;
  left: 12px;
  bottom: 12px;
  z-index: 2;
  list-style: none;
  margin: 0;
  padding: 8px 12px;
  display: flex;
  gap: 10px;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 2px 8px rgb(15 23 42 / 12%);
  font-size: 12px;
  color: var(--mp-gray-700);
}
.legend li {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.legend span {
  width: 10px;
  height: 10px;
  border-radius: 999px;
}
.list-box {
  flex: 0 0 420px;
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
.meta {
  font-size: 12px;
  color: var(--mp-color-text-muted);
}
.pad {
  margin: 0;
  padding: var(--mp-space-3) var(--mp-space-4);
  font-size: var(--mp-font-sm);
  color: var(--mp-gray-700);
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
  background: #fff6f5;
  box-shadow: inset 3px 0 0 #b91c1c;
}
.source {
  margin: 0;
  padding: var(--mp-space-3) var(--mp-space-5);
  border-top: 1px solid #efeae0;
  font-size: 12px;
  color: var(--mp-color-text-muted);
}
.source a {
  color: #b91c1c;
  font-weight: 700;
}
@media (max-width: 1023px) {
  .list-box {
    flex-basis: 360px;
  }
}

/* Phone: the map first; the first room's card sits in a sheet at the bottom of the map box. */
.phone .location-bar {
  padding: var(--mp-space-3);
  gap: var(--mp-space-2);
}
.phone .icon {
  display: none;
}
.phone .where {
  flex-basis: 100%;
}
.phone .where-name {
  font-size: var(--mp-font-md);
}
.phone .bar-actions {
  flex-basis: 100%;
}
.phone .bar-actions > * {
  flex: 1;
  justify-content: center;
}
.phone .place-form .ghost {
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
.phone .body {
  height: 540px;
}
.phone .legend {
  top: 10px;
  bottom: auto;
  left: 10px;
  padding: 6px 10px;
  gap: 8px;
  font-size: 11px;
}
.phone .source {
  display: none;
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
  padding: 8px var(--mp-space-4) var(--mp-space-2);
  border: none;
  background: none;
  color: inherit;
  text-align: left;
  cursor: pointer;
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
  font-weight: 700;
  color: #9f1c1c;
}
.peek b {
  font-size: var(--mp-font-md);
  color: var(--mp-color-text);
}
.sheet-card {
  padding: 0 var(--mp-space-4) var(--mp-space-4);
  overflow-y: auto;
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
  color: #fff;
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
.row-beds {
  font-size: var(--mp-font-sm);
  font-weight: 700;
  color: var(--mp-gray-700);
}
</style>
