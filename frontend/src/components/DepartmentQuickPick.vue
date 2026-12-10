<script setup lang="ts">
// "진료과를 이미 알고 있다면": common departments, the rest behind "더 보기".
import { ref } from 'vue'

import { COMMON_DEPARTMENTS, MORE_DEPARTMENTS } from '../stores/departments'

defineEmits<{ pick: [code: string] }>()
const expanded = ref(false)
</script>

<template>
  <section class="quick-pick" aria-labelledby="quick-pick-title">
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
  font-size: 16px;
}
.hint {
  margin: 4px 0 8px;
  font-size: 14px;
  color: #555;
}
.departments {
  list-style: none;
  margin: 0 0 8px;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
button {
  font: inherit;
  min-height: 44px;
  padding: 8px 14px;
  border-radius: 8px;
  border: 1px solid #ccc;
  background: #fff;
  color: #1b1f24;
}
.more {
  border: none;
  color: #2f6fde;
  padding: 8px 0;
}
</style>
