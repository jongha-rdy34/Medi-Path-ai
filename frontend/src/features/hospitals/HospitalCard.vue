<script setup lang="ts">
// One hospital: rank, name, distance, open badges, today's hours, address, call and directions.
// Used in the finder's list and in the phone's bottom sheet.
import { computed } from 'vue'

import { directionsUrl, formatDistance, formatHours, openBadge, todayHours } from './format'
import type { Hospital } from './types'

const props = defineProps<{ hospital: Hospital; rank: number; selected?: boolean; sheet?: boolean }>()

const badge = computed(() => openBadge(props.hospital.is_open_now))

// Status as an icon tile and words (design 2026-12-21, after e-gen): open now, night, weekend.
const CLOCK = 'M12 7v5l3 2M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z'
const statuses = computed(() => [
  { key: 'time', label: badge.value.label, tone: badge.value.tone, path: CLOCK },
  ...(props.hospital.has_night_hours
    ? [{ key: 'night', label: '야간 진료', tone: 'night', path: 'M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z' }]
    : []),
  ...(props.hospital.has_weekend_hours
    ? [{ key: 'weekend', label: '주말 진료', tone: 'weekend', path: 'M4 6h16v14H4zM4 10h16M8 3v4M16 3v4' }]
    : []),
])
const today = computed(() => todayHours(props.hospital.opening_hours))
</script>

<template>
  <article :class="['hospital-card', { selected, 'in-sheet': sheet }]">
    <div class="row">
      <span class="rank" data-test="rank">{{ rank }}</span>
      <div class="body">
        <div class="title">
          <span class="name">{{ hospital.name }}</span>
          <span class="dist">{{ formatDistance(hospital.distance_m) }}</span>
        </div>
        <p class="kind">{{ hospital.type }}<template v-if="today"> · {{ today }}</template></p>
        <p class="addr">{{ hospital.address }}</p>
        <ul class="statuses">
          <li v-for="st in statuses" :key="st.key" data-test="status">
            <span :class="['tile', st.tone]">
              <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path :d="st.path" /></svg>
            </span>
            {{ st.label }}
          </li>
        </ul>
        <div class="actions">
          <a v-if="hospital.phone" class="call" :href="`tel:${hospital.phone}`" @click.stop>
            {{ sheet ? '전화하기' : `전화 ${hospital.phone}` }}
          </a>
          <a
            class="route"
            data-test="directions"
            :href="directionsUrl(hospital.name, hospital.location)"
            target="_blank"
            rel="noopener"
            @click.stop
          >
            길찾기
          </a>
        </div>
        <details v-if="hospital.opening_hours.length" @click.stop>
          <summary>요일별 진료시간</summary>
          <ul class="hours">
            <li v-for="d in hospital.opening_hours" :key="d.day">{{ formatHours(d) }}</li>
          </ul>
        </details>
      </div>
    </div>
  </article>
</template>

<style scoped>
.hospital-card {
  padding: var(--mp-space-4);
  border: 1px solid var(--mp-color-border);
  border-radius: 16px;
  background: var(--mp-color-surface);
  transition:
    border-color 0.15s,
    box-shadow 0.15s;
}
.hospital-card.selected {
  border-color: var(--mp-color-primary);
  box-shadow: 0 0 0 3px rgb(30 107 102 / 15%);
}
.hospital-card.in-sheet {
  padding: 0;
  border: none;
  box-shadow: none;
}
.row {
  display: flex;
  gap: var(--mp-space-3);
  align-items: flex-start;
}
.rank {
  flex: none;
  width: 28px;
  height: 28px;
  border-radius: var(--mp-radius-pill);
  background: var(--mp-color-primary-soft);
  color: var(--mp-color-primary-strong);
  font-size: 13px;
  font-weight: 800;
  display: flex;
  align-items: center;
  justify-content: center;
}
.selected .rank {
  background: var(--mp-color-primary);
  color: var(--mp-color-on-primary);
}
.body {
  flex: 1;
  min-width: 0;
}
.title {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: var(--mp-space-2);
}
.name {
  font-size: 17px;
  font-weight: 800;
  word-break: keep-all;
}
.dist {
  flex: none;
  font-size: var(--mp-font-sm);
  font-weight: 700;
  color: var(--mp-color-primary-strong);
}
.kind {
  margin: 4px 0 0;
  font-size: var(--mp-font-xs);
  color: var(--mp-color-text-muted);
}
.statuses {
  list-style: none;
  margin: var(--mp-space-2) 0 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
}
.statuses li {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--mp-font-xs);
  font-weight: 700;
  color: var(--mp-gray-700);
}
.tile {
  width: 22px;
  height: 22px;
  border-radius: 6px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.tile svg {
  width: 14px;
  height: 14px;
  fill: none;
  stroke: #fff;
  stroke-width: 2.2;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.tile.open {
  background: #15803d;
}
.tile.closed,
.tile.unknown {
  background: #94a3b8;
}
.tile.night {
  background: #4338ca;
}
.tile.weekend {
  background: #c2410c;
}
.addr {
  margin: 2px 0 0;
  font-size: var(--mp-font-sm);
  color: var(--mp-gray-700);
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--mp-space-2);
  margin-top: var(--mp-space-3);
}
.in-sheet .actions {
  display: grid;
  grid-template-columns: 1fr 1fr;
}
.call,
.route {
  min-height: 40px;
  padding: 0 14px;
  border-radius: var(--mp-radius-md);
  font-size: var(--mp-font-sm);
  font-weight: 700;
  text-decoration: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.in-sheet .call,
.in-sheet .route {
  min-height: 46px;
  font-size: var(--mp-font-md);
}
.call {
  background: var(--mp-color-primary);
  color: var(--mp-color-on-primary);
}
.route {
  border: 1px solid var(--mp-color-border);
  color: var(--mp-color-text);
}
details {
  margin-top: var(--mp-space-2);
  font-size: var(--mp-font-xs);
  color: var(--mp-gray-700);
}
summary {
  cursor: pointer;
  font-weight: 700;
}
.hours {
  margin: 4px 0 0;
  padding-left: 16px;
}
</style>
