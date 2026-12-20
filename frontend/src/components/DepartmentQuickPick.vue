<script setup lang="ts">
// "진료과를 이미 알고 있다면": common departments, the rest behind "더 보기".
import { ref } from 'vue'

import { COMMON_DEPARTMENTS, MORE_DEPARTMENTS } from '../stores/departments'

defineEmits<{ pick: [code: string] }>()
const expanded = ref(false)
</script>

<template>
  <section class="quick-pick mp-card" aria-labelledby="quick-pick-title">
    <h2 id="quick-pick-title">진료과를 이미 알고 있다면</h2>
    <p class="hint">진료과를 누르면 증상 분석 없이 주변 병원을 바로 보여 드려요.</p>
    <ul class="departments">
      <li v-for="d in COMMON_DEPARTMENTS" :key="d.code">
        <button type="button" data-test="department" @click="$emit('pick', d.code)">{{ d.name }}</button>
      </li>
    </ul>
    <ul v-if="expanded" id="more-departments" class="departments">
      <li v-for="d in MORE_DEPARTMENTS" :key="d.code">
        <button type="button" data-test="department" @click="$emit('pick', d.code)">{{ d.name }}</button>
      </li>
    </ul>
    <button
      type="button"
      class="more"
      data-test="more-departments"
      aria-controls="more-departments"
      :aria-expanded="expanded"
      @click="expanded = !expanded"
    >
      {{ expanded ? '접기' : '더 보기' }}
    </button>
  </section>
</template>

<style scoped>
.quick-pick h2 {
  margin: 0;
  font-size: var(--mp-font-md);
}
.hint {
  margin: var(--mp-space-1) 0 var(--mp-space-3);
  font-size: var(--mp-font-sm);
  color: var(--mp-color-text-muted);
}
.departments {
  list-style: none;
  margin: 0 0 var(--mp-space-2);
  padding: 0;
  display: grid;
  /* 136px fits the longest names (7 chars, e.g. 정신건강의학과) on one line.
     On very narrow phones min() keeps two columns instead of dropping to one. */
  grid-template-columns: repeat(auto-fill, minmax(min(136px, calc((100% - var(--mp-space-2)) / 2)), 1fr));
  gap: var(--mp-space-2);
}
.departments button {
  width: 100%;
  min-height: var(--mp-touch-min);
  padding: var(--mp-space-2) var(--mp-space-1);
  border-radius: var(--mp-radius-md);
  border: 1px solid var(--mp-gray-300);
  background: var(--mp-color-surface);
  color: var(--mp-color-text);
  cursor: pointer;
  word-break: keep-all;
  /* Last resort: wrap inside the button rather than spill out of it. */
  overflow-wrap: anywhere;
}
.departments button:hover {
  border-color: var(--mp-color-primary);
  color: var(--mp-color-primary);
}
.more {
  min-height: var(--mp-touch-min);
  padding: var(--mp-space-2) 0;
  border: none;
  background: none;
  color: var(--mp-color-primary);
  font-weight: 600;
  cursor: pointer;
}
</style>
