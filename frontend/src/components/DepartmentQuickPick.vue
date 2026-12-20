<script setup lang="ts">
// "진료과를 이미 알고 있다면": the 10 common departments as a 5 × 2 grid of cards (icon, name,
// typical symptoms), the rest behind "더 보기". Design proposal 2026-12-20.
import { ref } from 'vue'

import { COMMON_DEPARTMENTS, MORE_DEPARTMENTS } from '../stores/departments'

defineEmits<{ pick: [code: string] }>()
const expanded = ref(false)

// Typical reasons to visit, in plain words (guidance only, not a diagnosis). Icons: 24px strokes.
const DETAILS: Record<string, { desc: string; icon: string }> = {
  '01': { desc: '감기, 만성 질환, 위장 장애, 종합 검진', icon: 'M6 3v6a4 4 0 0 0 8 0V3M10 13v3a5 5 0 0 0 10 0v-2M20 12a2 2 0 1 0 0-.01' },
  '13': { desc: '기침, 비염, 인후통, 편도선염', icon: 'M7 9a5 5 0 1 1 10 0c0 3-3 4-3 7a3 3 0 0 1-6 0M10 9a2 2 0 1 1 4 0' },
  '05': { desc: '관절, 척추 통증, 골절, 물리치료', icon: 'M7 4a2 2 0 1 0-2 3l12 12a2 2 0 1 0 2-3L7 4z' },
  '11': { desc: '영유아 검진, 소아 발열, 예방접종', icon: 'M12 4a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM9.5 10h.01M14.5 10h.01M10 13c1 .8 3 .8 4 0M6 21c1-3 3.5-4.5 6-4.5s5 1.5 6 4.5' },
  '14': { desc: '여드름, 아토피, 알레르기', icon: 'M4 16c2-2 4-2 6 0s4 2 6 0 3-2 4-1M4 11c2-2 4-2 6 0s4 2 6 0 3-2 4-1' },
  '12': { desc: '시력 저하, 안구건조증, 결막염', icon: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z' },
  '10': { desc: '여성 건강, 산전 검사, 검진', icon: 'M12 2.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM9 21v-6l-1-3a4 4 0 0 1 4-4c2 0 3 1 4 3 1.5 3 .5 6-3 6M12 21v-4' },
  '15': { desc: '배뇨 불편, 신장, 전립선 검사', icon: 'M12 3 5 6v5c0 4.5 3 8 7 10 4-2 7-5.5 7-10V6l-7-3zM12 9v5M9.5 11.5h5' },
  '02': { desc: '두통, 어지럼증, 손발 저림', icon: 'M9 4a3 3 0 0 0-3 3 3 3 0 0 0-2 5 3 3 0 0 0 2 5 3 3 0 0 0 6 1V5a3 3 0 0 0-3-1zM15 4a3 3 0 0 1 3 3 3 3 0 0 1 2 5 3 3 0 0 1-2 5 3 3 0 0 1-6 1' },
  '03': { desc: '스트레스, 불면증, 우울감', icon: 'M12 20s-8-4.5-8-10a4.5 4.5 0 0 1 8-2.8A4.5 4.5 0 0 1 20 10c0 5.5-8 10-8 10z' },
}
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
/* 5 × 2 on wide screens, then 3 and 2 columns. */
.departments {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: var(--mp-space-3);
}
@media (max-width: 960px) {
  .departments {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (max-width: 600px) {
  .departments {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (min-width: 1024px) {
  .quick-pick {
    gap: var(--mp-space-3);
  }
  h2 {
    font-size: 20px;
  }
  .card {
    gap: 4px;
    padding: var(--mp-space-3) 14px;
  }
  .card svg {
    width: 26px;
    height: 26px;
  }
  .name {
    font-size: 15px;
  }
  .desc {
    font-size: 12px;
  }
}
/* 320px phones: two cards of ~138px still fit the longest name (정신건강의학과) on one line. */
@media (max-width: 400px) {
  .departments {
    gap: var(--mp-space-2);
  }
  .card {
    padding: var(--mp-space-3);
  }
  .card .name {
    font-size: 15px;
    letter-spacing: -0.02em;
  }
}
.card {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  padding: var(--mp-space-4);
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
  font-size: var(--mp-font-md);
  font-weight: 700;
}
.desc {
  font-size: var(--mp-font-xs);
  line-height: 1.5;
  color: var(--mp-color-text-muted);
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
</style>
