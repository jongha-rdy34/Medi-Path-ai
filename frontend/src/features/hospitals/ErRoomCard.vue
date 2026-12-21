<script setup lang="ts">
// One emergency room in the ER finder's list and in its phone sheet (design 2026-12-21): rank in
// the bed-status colour, distance, name, the bed box, level and when the hospital entered the
// numbers, address, a row of tiles (pediatric beds, equipment), and the ER phone (with its
// number, so it is clear where the call goes) and route links.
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
// Design A (2026-12-21): one row of tiles under the address. Today the contract (0.8.1) has the
// pediatric ER beds and the equipment; more bed kinds (분만실, 격리) join this row when it grows.
type Tile = { label: string; value: string; tone: 'yes' | 'no' | 'na' }
const tiles = computed<Tile[]>(() => {
  const kids = props.room.beds.pediatric_available
  const pediatric: Tile = {
    label: '응급실 소아',
    value: kids === null ? '–' : String(Math.max(kids, 0)),
    tone: kids === null ? 'na' : kids > 0 ? 'yes' : 'no',
  }
  return [
    pediatric,
    ...EQUIPMENT.map(([k, label]): Tile => {
      const v = props.room.equipment[k]
      return { label, value: v === null ? '–' : v ? '가능' : '불가', tone: v === null ? 'na' : v ? 'yes' : 'no' }
    }),
  ]
})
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
      <ul class="tiles" aria-label="소아 병상과 장비" data-test="er-equipment">
        <li v-for="t in tiles" :key="t.label" :class="['tile', t.tone]" data-test="er-tile">
          <small>{{ t.label }}</small>
          <b>{{ t.value }}</b>
        </li>
      </ul>
      <div class="actions">
        <a v-if="phone" class="call" :href="`tel:${phone}`" data-test="er-call" @click.stop>
          <span>응급실 전화</span>
          <span class="num">{{ phone }}</span>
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
.tiles {
  list-style: none;
  margin: var(--mp-space-3) 0 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 6px;
}
.tile {
  min-width: 0;
  padding: 6px 4px;
  border-radius: 8px;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
}
.tile small {
  font-size: 11px;
  color: var(--mp-gray-700);
  white-space: nowrap;
}
.tile b {
  font-size: 15px;
  line-height: 1.3;
}
.tile.yes {
  background: #e7f6ec;
  color: #15803d;
}
.tile.no {
  background: #fee2e2;
  color: #b91c1c;
}
.tile.na {
  background: #f1f5f9;
  color: #94a3b8;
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
  gap: 6px;
  white-space: nowrap;
  background: var(--mp-color-danger);
  color: var(--mp-color-on-danger);
}
.route {
  border: 1px solid var(--mp-color-border);
  color: var(--mp-color-text);
  font-weight: 700;
}
.num {
  font-weight: 600;
}
.in-sheet .call {
  flex: 1.4;
  flex-direction: column;
  justify-content: center;
  gap: 0;
  min-height: 52px;
  line-height: 1.2;
}
.in-sheet .num {
  font-size: var(--mp-font-xs);
}
.in-sheet .route {
  flex: 1;
  justify-content: center;
  min-height: 48px;
}
</style>
