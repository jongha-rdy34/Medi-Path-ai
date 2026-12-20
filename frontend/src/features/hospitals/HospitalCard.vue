<script setup lang="ts">
// One hospital: rank, name, distance, open badges, today's hours, address, call and directions.
// Used in the finder's list and in the phone's bottom sheet.
import { computed } from 'vue'

import { directionsUrl, formatDistance, formatHours, openBadge, todayHours } from './format'
import type { Hospital } from './types'

const props = defineProps<{ hospital: Hospital; rank: number; selected?: boolean; sheet?: boolean }>()

const badge = computed(() => openBadge(props.hospital.is_open_now))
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
        <div class="badges">
          <span :class="['badge', badge.tone]">{{ badge.label }}</span>
          <span v-if="hospital.has_night_hours" class="badge night">야간</span>
          <span v-if="hospital.has_weekend_hours" class="badge weekend">주말</span>
          <span class="kind">{{ hospital.type }}<template v-if="today"> · {{ today }}</template></span>
        </div>
        <p class="addr">{{ hospital.address }}</p>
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
.badges {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 6px;
}
.badge {
  padding: 2px 8px;
  border-radius: var(--mp-radius-pill);
  font-size: 12px;
  font-weight: 700;
}
.open {
  background: #e7f6ec;
  color: #15803d;
}
.closed,
.unknown {
  background: #f1f5f9;
  color: var(--mp-color-text-muted);
}
.night {
  background: #eef2ff;
  color: #4338ca;
}
.weekend {
  background: #fff1e6;
  color: #b45309;
}
.kind {
  font-size: var(--mp-font-xs);
  color: var(--mp-color-text-muted);
}
.addr {
  margin: var(--mp-space-2) 0 0;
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
