<script setup lang="ts">
// One emergency room in the ER finder's list and in its phone sheet (design 2026-12-21): rank in
// the bed-status colour, distance, name, the bed box, level and when the hospital entered the
// numbers, address, available equipment, and the ER phone and route links.
import { computed } from 'vue'

import { BED_COLORS, bedBox } from './emergency'
import { directionsUrl, formatDistance, formatTime } from './format'
import type { EmergencyRoom } from './types'

const props = defineProps<{
  room: EmergencyRoom
  rank: number
  selected?: boolean
  inSheet?: boolean
}>()

const EQUIPMENT: [keyof EmergencyRoom['equipment'], string][] = [
  ['ct', 'CT'],
  ['mri', 'MRI'],
  ['angiography', '혈관조영'],
  ['ventilator', '인공호흡기'],
]

const box = computed(() => bedBox(props.room))
const color = computed(() => BED_COLORS[box.value.tone])
const phone = computed(() => props.room.er_phone ?? props.room.phone)
const equipment = computed(() => EQUIPMENT.filter(([k]) => props.room.equipment[k] === true).map(([, n]) => n))
const pediatric = computed(() => props.room.beds.pediatric_available ?? 0)
const meta = computed(() =>
  [props.room.level, props.room.updated_at ? `${formatTime(props.room.updated_at)} 입력` : null]
    .filter(Boolean)
    .join(' · '),
)
</script>

<template>
  <article :class="['room', { selected, 'in-sheet': inSheet }]" data-test="er-item">
    <div class="side">
      <span class="rank" :style="{ background: color }">{{ rank }}</span>
      <span class="dist">{{ formatDistance(room.distance_m) }}</span>
    </div>
    <div class="main">
      <div class="top">
        <h3 data-test="er-name">{{ room.name }}</h3>
        <span :class="['beds', box.tone]" data-test="er-beds">
          <small>{{ box.label }}</small>
          <b>{{ box.count }}</b>
        </span>
      </div>
      <p v-if="meta" class="meta">{{ meta }}</p>
      <p class="addr">{{ room.address }}</p>
      <ul v-if="equipment.length || pediatric > 0" class="chips" data-test="er-equipment">
        <li v-if="pediatric > 0" class="kid">소아 병상 {{ pediatric }}</li>
        <li v-for="e in equipment" :key="e">{{ e }}</li>
      </ul>
      <div class="actions">
        <a v-if="phone" class="call" :href="`tel:${phone}`" data-test="er-call" @click.stop>
          응급실 전화<span v-if="!inSheet">&nbsp;{{ phone }}</span>
        </a>
        <a
          class="route"
          :href="directionsUrl(room.name, room.location)"
          target="_blank"
          rel="noopener"
          data-test="er-directions"
          @click.stop
          >길찾기</a
        >
      </div>
    </div>
  </article>
</template>

<style scoped>
.room {
  display: flex;
  gap: var(--mp-space-3);
  padding: var(--mp-space-4);
}
.room.in-sheet {
  padding: 0;
}
.side {
  flex: none;
  width: 44px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}
.rank {
  width: 28px;
  height: 28px;
  border-radius: var(--mp-radius-pill);
  color: #fff;
  font-size: 13px;
  font-weight: 800;
  display: flex;
  align-items: center;
  justify-content: center;
}
.dist {
  font-size: 12px;
  color: var(--mp-color-text-muted);
  white-space: nowrap;
}
.main {
  flex: 1;
  min-width: 0;
}
.top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: var(--mp-space-2);
}
h3 {
  margin: 0;
  font-size: var(--mp-font-md);
  font-weight: 800;
  word-break: keep-all;
}
.beds {
  flex: none;
  min-width: 64px;
  padding: 4px 8px;
  border-radius: 10px;
  display: flex;
  flex-direction: column;
  align-items: center;
}
.beds small {
  font-size: 11px;
  font-weight: 700;
}
.beds b {
  font-size: 18px;
  line-height: 1.1;
}
.beds.available {
  background: #e7f6ec;
  color: #15803d;
}
.beds.crowded {
  background: #fff1e6;
  color: #c2410c;
}
.beds.full {
  background: #fee2e2;
  color: #b91c1c;
}
.beds.overcrowded {
  background: #fde2e2;
  color: #7f1d1d;
}
.beds.unknown {
  background: #f1f5f9;
  color: #64748b;
}
.meta,
.addr {
  margin: 2px 0 0;
  font-size: var(--mp-font-xs);
  color: var(--mp-color-text-muted);
}
.addr {
  color: var(--mp-gray-700);
}
.chips {
  list-style: none;
  margin: var(--mp-space-2) 0 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.chips li {
  padding: 2px 8px;
  border-radius: 6px;
  background: #eef2ff;
  color: #3730a3;
  font-size: 12px;
  font-weight: 700;
}
.chips .kid {
  background: #fff1e6;
  color: #c2410c;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: var(--mp-space-3);
}
.call,
.route {
  min-height: 40px;
  padding: 0 12px;
  border-radius: 8px;
  font-size: var(--mp-font-sm);
  font-weight: 800;
  text-decoration: none;
  display: inline-flex;
  align-items: center;
}
.call {
  white-space: nowrap;
  background: var(--mp-color-danger);
  color: var(--mp-color-on-danger);
}
.route {
  border: 1px solid var(--mp-color-border);
  color: var(--mp-color-text);
  font-weight: 700;
}
.in-sheet .call {
  flex: 1.4;
  justify-content: center;
  min-height: 48px;
}
.in-sheet .route {
  flex: 1;
  justify-content: center;
  min-height: 48px;
}
</style>
