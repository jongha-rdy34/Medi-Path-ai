<script setup lang="ts">
// Nearby emergency rooms with realtime beds (T60, @ley-21). Shown on an emergency result under
// the 119 banner. Data: GET /api/emergency-rooms (contract 0.8.1): the Kafka/Flink table, or,
// when the table is empty (production, #73), the public API asked directly by the backend.
// The position is only used for this request; it is not stored.
// Before asking for the location we check that the source answers with a fixed point (0, 0): it
// answers an empty 200 when it works, 503 emergency_source_unavailable when it cannot. On 503 the
// card hides itself (the 119 banner above stays).
import { computed, onMounted, ref } from 'vue'

import { HospitalSearchError, searchEmergencyRooms } from './api'
import { formatDistance, formatTime } from './format'
import type { BedStatus, EmergencyRoom, EmergencyRoomSearchResponse } from './types'

const GEO_ERRORS: Record<number, string> = {
  1: '위치 권한이 거부되어 가까운 응급실을 찾을 수 없어요.',
  2: '현재 위치를 알 수 없어 가까운 응급실을 찾을 수 없어요.',
  3: '위치를 확인하는 데 시간이 너무 오래 걸렸어요.',
}
const CALL_119 = '위급하면 바로 119에 전화하세요.'

const UNAVAILABLE = 'emergency_source_unavailable'
const state = ref<'checking' | 'hidden' | 'locating' | 'loading' | 'done' | 'error'>('checking')
const error = ref('')
const data = ref<EmergencyRoomSearchResponse | null>(null)

const collectedAt = computed(() => (data.value ? formatTime(data.value.collected_at) : ''))

function beds(r: EmergencyRoom): { label: string; tone: BedStatus } {
  switch (r.bed_status) {
    case 'available':
      return { label: `남은 병상 ${r.beds.available}`, tone: 'available' }
    case 'full':
      return { label: '만석', tone: 'full' }
    case 'overcrowded':
      return { label: '과밀', tone: 'overcrowded' }
    default:
      return { label: '병상 정보 없음', tone: 'unknown' }
  }
}

function equipment(r: EmergencyRoom): string {
  const names: [keyof EmergencyRoom['equipment'], string][] = [
    ['ct', 'CT'],
    ['mri', 'MRI'],
    ['angiography', '혈관조영'],
    ['ventilator', '인공호흡기'],
  ]
  const ok = names.filter(([k]) => r.equipment[k] === true).map(([, n]) => n)
  return ok.length ? `${ok.join('·')} 가능` : ''
}

function phone(r: EmergencyRoom): string | null {
  return r.er_phone ?? r.phone
}

async function load(lat: number, lng: number) {
  state.value = 'loading'
  try {
    data.value = await searchEmergencyRooms({ lat, lng })
    state.value = 'done'
  } catch (e) {
    if (e instanceof HospitalSearchError && e.code === UNAVAILABLE) {
      state.value = 'hidden'
      return
    }
    error.value = e instanceof HospitalSearchError ? e.message : `응급실 정보를 불러오지 못했어요. ${CALL_119}`
    state.value = 'error'
  }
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

function locate() {
  error.value = ''
  if (!navigator.geolocation) {
    error.value = `이 브라우저는 위치 확인을 지원하지 않아요. ${CALL_119}`
    state.value = 'error'
    return
  }
  state.value = 'locating'
  navigator.geolocation.getCurrentPosition(
    (pos) => load(pos.coords.latitude, pos.coords.longitude),
    (err) => {
      error.value = `${GEO_ERRORS[err.code] ?? '현재 위치를 확인하지 못했어요.'} ${CALL_119}`
      state.value = 'error'
    },
    { timeout: 15000, maximumAge: 60000 },
  )
}

onMounted(async () => {
  if (await hasData()) locate()
  else state.value = 'hidden'
})
</script>

<template>
  <section v-if="state !== 'hidden' && state !== 'checking'" class="mp-card er" aria-labelledby="er-title" data-test="nearby-er">
    <header class="head">
      <h2 id="er-title">가까운 응급실</h2>
      <span v-if="state === 'done'" class="time">{{ collectedAt }} 기준</span>
    </header>

    <p v-if="data" class="notice" data-test="er-notice">{{ data.notice }}</p>
    <p v-if="data?.stale" class="stale" data-test="er-stale">
      병상 정보가 한동안 갱신되지 않았어요. 실제와 다를 수 있으니 꼭 전화로 확인하세요.
    </p>

    <p v-if="state === 'locating' || state === 'loading'" class="muted" aria-live="polite">
      {{ state === 'locating' ? '현재 위치를 확인하고 있어요…' : '가까운 응급실을 찾고 있어요…' }}
    </p>

    <div v-else-if="state === 'error'" class="error" role="alert" data-test="er-error">
      <p>{{ error }}</p>
      <button type="button" class="mp-button mp-button--secondary" data-test="er-retry" @click="locate">
        다시 시도
      </button>
    </div>

    <p v-else-if="data && data.items.length === 0" class="muted" data-test="er-empty">
      10km 안에서 응급실을 찾지 못했어요. {{ CALL_119 }}
    </p>

    <ol v-else-if="data" class="list">
      <li v-for="r in data.items" :key="r.emergency_room_id" class="item" data-test="er-item">
        <div class="row">
          <h3 data-test="er-name">{{ r.name }}</h3>
          <span class="badge" :class="beds(r).tone" data-test="er-beds">{{ beds(r).label }}</span>
        </div>
        <p class="meta">
          <span>{{ formatDistance(r.distance_m) }}</span>
          <span v-if="r.level">{{ r.level }}</span>
          <span v-if="r.updated_at">{{ formatTime(r.updated_at) }} 입력</span>
        </p>
        <p v-if="equipment(r)" class="meta">{{ equipment(r) }}</p>
        <a v-if="phone(r)" class="call" :href="`tel:${phone(r)}`" data-test="er-call">
          응급실 전화 {{ phone(r) }}
        </a>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.er {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-3);
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: var(--mp-space-2);
}
h2 {
  margin: 0;
  font-size: var(--mp-font-lg);
}
.time,
.muted,
.meta {
  color: var(--mp-color-text-muted);
  font-size: var(--mp-font-sm);
}
.notice,
.stale {
  margin: 0;
  padding: var(--mp-space-2) var(--mp-space-3);
  border: 1px solid var(--mp-color-notice-border);
  border-radius: var(--mp-radius-md);
  background: var(--mp-color-notice-bg);
  color: var(--mp-color-notice-text);
  font-size: var(--mp-font-sm);
}
.stale {
  font-weight: 600;
}
.error {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-2);
  color: var(--mp-color-danger);
}
.error p {
  margin: 0;
}
.error .mp-button {
  align-self: flex-start;
  min-height: var(--mp-touch-min);
}
.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
}
.item {
  padding: var(--mp-space-3) 0;
  border-top: 1px solid var(--mp-color-border);
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-1);
}
.row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--mp-space-2);
}
h3 {
  margin: 0;
  font-size: var(--mp-font-md);
}
.meta {
  margin: 0;
  display: flex;
  flex-wrap: wrap;
  gap: var(--mp-space-1) var(--mp-space-3);
}
.badge {
  flex: none;
  padding: 2px var(--mp-space-2);
  border-radius: var(--mp-radius-pill);
  font-size: var(--mp-font-sm);
  font-weight: 600;
  white-space: nowrap;
}
.badge.available {
  background: #1a7f42; /* #40: white text 5.05:1 */
  color: var(--mp-gray-0);
}
.badge.full {
  background: var(--mp-gray-500);
  color: var(--mp-gray-0);
}
.badge.overcrowded {
  background: var(--mp-color-danger);
  color: var(--mp-color-on-danger);
}
.badge.unknown {
  background: var(--mp-gray-100);
  color: var(--mp-gray-700);
}
.call {
  align-self: flex-start;
  display: inline-flex;
  align-items: center;
  min-height: var(--mp-touch-min);
  font-weight: 600;
  color: var(--mp-color-primary-strong);
}
</style>
