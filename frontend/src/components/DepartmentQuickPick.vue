<script setup lang="ts">
// "진료과를 이미 알고 있다면": the 10 common departments as cards (icon, name, typical symptoms),
// the rest behind "더 보기". Design 2026-12-21: 4 × 3 with "실시간 응급실" first, two rows tall, so
// the realtime ER beds are one tap from the first screen; on a phone every card is one short row
// (icon + name) so the whole block fits in about two thirds of the screen.
import { ref } from 'vue'

import { COMMON_DEPARTMENTS, MORE_DEPARTMENTS } from '../stores/departments'
import { DEPARTMENT_DETAILS as DETAILS } from './departmentDetails'

defineEmits<{ pick: [code: string]; emergency: [] }>()
const expanded = ref(false)

</script>

<template>
  <section class="quick-pick" aria-labelledby="quick-pick-title">
    <div class="head">
      <div>
        <h2 id="quick-pick-title" tabindex="-1">진료과를 이미 알고 있다면</h2>
        <p class="hint">진료과를 누르면 증상 분석 없이 주변 병원을 바로 보여 드려요.</p>
      </div>
      <button
        type="button"
        class="more"
        data-test="more-departments"
        aria-controls="more-departments"
        :aria-expanded="expanded"
        @click="expanded = !expanded"
      >
        {{ expanded ? '접기' : '진료과 더 보기' }}
      </button>
    </div>
    <ul class="departments">
      <li class="er-cell">
        <button type="button" class="card er" data-test="er-entry" @click="$emit('emergency')">
          <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
            <path d="M3 21h18M5 21V8l7-4 7 4v13M10 21v-5h4v5M12 8v4M10 10h4" />
          </svg>
          <span class="name">실시간 응급실</span>
          <span class="desc">가까운 응급실과 지금 남은 병상을 바로 보여 드려요.</span>
          <span class="go">응급실 보기 →</span>
        </button>
      </li>
      <li v-for="(d, i) in COMMON_DEPARTMENTS" :key="d.code">
        <button type="button" :class="['card', { featured: i === 0 }]" data-test="department" @click="$emit('pick', d.code)">
          <span class="top">
            <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path :d="DETAILS[d.code]?.icon" /></svg>
            <span v-if="i === 0" class="badge">자주 찾는</span>
          </span>
          <span class="name">{{ d.name }}</span>
          <span class="desc">{{ DETAILS[d.code]?.desc }}</span>
        </button>
      </li>
    </ul>
    <ul v-if="expanded" id="more-departments" class="more-list">
      <li v-for="d in MORE_DEPARTMENTS" :key="d.code">
        <button type="button" class="pill" data-test="department" @click="$emit('pick', d.code)">
          <span class="name">{{ d.name }}</span>
        </button>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.quick-pick {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-4);
}
.head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--mp-space-2);
}
h2 {
  margin: 0;
  font-size: 24px;
  font-weight: 800;
}
h2:focus {
  outline: none;
}
.hint {
  margin: var(--mp-space-1) 0 0;
  font-size: var(--mp-font-sm);
  color: var(--mp-color-text-muted);
}
.departments,
.more-list {
  list-style: none;
  margin: 0;
  padding: 0;
}
/* 4 × 3 (the ER card takes two rows of the first column), 3 columns on tablets, then a compact
   2-column list on phones. */
.departments {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  grid-auto-rows: minmax(164px, auto);
  gap: var(--mp-space-3);
}
.er-cell {
  grid-row: span 2;
}
.card {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--mp-space-2);
  padding: 20px 18px;
  border: 1px solid var(--mp-color-border);
  border-radius: 16px;
  background: var(--mp-color-surface);
  color: var(--mp-color-text);
  text-align: left;
  cursor: pointer;
  word-break: keep-all;
  transition:
    border-color 0.15s,
    box-shadow 0.15s;
}
.card:hover {
  border-color: var(--mp-color-primary);
  box-shadow: 0 6px 18px rgb(30 107 102 / 12%);
}
.card.featured {
  background: var(--mp-color-primary-soft);
  border-color: rgb(30 107 102 / 30%);
}
.top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  width: 100%;
}
.card svg {
  width: 30px;
  height: 30px;
  fill: none;
  stroke: var(--mp-color-primary);
  stroke-width: 1.6;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.badge {
  padding: 2px 10px;
  border: 1px solid rgb(30 107 102 / 30%);
  border-radius: var(--mp-radius-pill);
  background: var(--mp-color-surface);
  color: var(--mp-color-primary-strong);
  font-size: 12px;
  font-weight: 700;
}
.name {
  font-size: 20px;
  font-weight: 700;
}
.desc {
  font-size: 15px;
  line-height: 1.5;
  color: var(--mp-color-text-muted);
}
/* The ER card: the same box, icon, name and text sizes as a department, in red. */
.card.er {
  border-color: #f3c9c4;
  background: #fff1ef;
  color: #7f1d1d;
}
.card.er:hover {
  border-color: #e57f74;
  box-shadow: 0 8px 22px rgb(185 28 28 / 16%);
}
.card.er svg {
  stroke: #b91c1c;
}
.card.er .name {
  font-weight: 800;
}
.card.er .desc {
  color: #9f1c1c;
}
.go {
  margin-top: auto;
  font-size: var(--mp-font-sm);
  font-weight: 800;
  color: #b91c1c;
}
.more-list {
  display: flex;
  flex-wrap: wrap;
  gap: var(--mp-space-2);
}
.pill {
  min-height: var(--mp-touch-min);
  padding: 0 var(--mp-space-4);
  border: 1px solid var(--mp-color-border);
  border-radius: var(--mp-radius-pill);
  background: var(--mp-color-surface);
  color: var(--mp-color-text);
  cursor: pointer;
}
.pill:hover {
  border-color: var(--mp-color-primary);
  color: var(--mp-color-primary);
}
.more {
  min-height: var(--mp-touch-min);
  padding: 0;
  border: none;
  background: none;
  color: var(--mp-color-primary);
  font-size: var(--mp-font-sm);
  font-weight: 700;
  cursor: pointer;
}
@media (max-width: 960px) {
  .departments {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (max-width: 600px) {
  .departments {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    grid-auto-rows: auto;
    gap: 10px;
  }
  .er-cell {
    grid-row: auto;
    grid-column: 1 / -1;
  }
  .card {
    flex-direction: row;
    align-items: center;
    gap: 10px;
    padding: 12px 14px;
  }
  .card svg {
    width: 24px;
    height: 24px;
    flex: none;
  }
  .top {
    width: auto;
  }
  .badge,
  .desc {
    display: none;
  }
  .card .name {
    font-size: var(--mp-font-md);
  }
  .card.er {
    padding: 14px 16px;
  }
  .card.er .name {
    font-size: 18px;
  }
  .card.er .go {
    margin: 0 0 0 auto;
  }
}
/* 320px phones: two cards of ~138px still fit the longest name (정신건강의학과) on one line. */
@media (max-width: 400px) {
  .card .name {
    font-size: 15px;
    letter-spacing: -0.02em;
  }
}
</style>
