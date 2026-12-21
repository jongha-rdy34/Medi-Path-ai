<script setup lang="ts">
// The large department card on top of both hospital pages (design 2026-12-21): the department the
// user picked ("선택한 진료과") or the one the analysis recommends ("권장 진료과"). Guidance only.
import { computed } from 'vue'

import { DEFAULT_ICON, DEPARTMENT_DETAILS } from './departmentDetails'

const props = defineProps<{
  label: string
  code: string
  name: string
  line1: string
  line2?: string
  symptoms?: string[]
  switchable?: boolean
}>()
defineEmits<{ switch: [] }>()

const icon = computed(() => DEPARTMENT_DETAILS[props.code]?.icon ?? DEFAULT_ICON)

// A button, not an #anchor: a hash change would count as a history step in this app.
function toHospitals() {
  document.getElementById('nearby-hospitals')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
</script>

<template>
  <section class="department-card" data-test="department-card" aria-labelledby="department-card-name">
    <span class="icon" aria-hidden="true">
      <svg viewBox="0 0 24 24" focusable="false"><path :d="icon" /></svg>
    </span>
    <div class="text">
      <span class="label" data-test="department-label">{{ label }}</span>
      <h2 id="department-card-name">{{ name }}</h2>
      <p class="line1">{{ line1 }}</p>
      <ul v-if="symptoms?.length" class="basis" aria-label="근거 증상">
        <li v-for="s in symptoms" :key="s" data-test="basis-symptom">{{ s }}</li>
      </ul>
      <p v-if="line2" class="line2">{{ line2 }}</p>
    </div>
    <div class="actions">
      <button type="button" class="go" data-test="to-hospitals" @click="toHospitals">
        <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
          <path d="M12 21s7-6.2 7-12a7 7 0 1 0-14 0c0 5.8 7 12 7 12z" />
          <circle cx="12" cy="9" r="2.5" />
        </svg>
        <span>주변 {{ name }} 보기 ↓</span>
      </button>
      <button v-if="switchable" type="button" class="switch" data-test="switch-department" @click="$emit('switch')">
        다른 진료과 고르기
      </button>
    </div>
  </section>
</template>

<style scoped>
.department-card {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: var(--mp-space-4) var(--mp-space-5);
  padding: 22px;
  border: 1px solid #b5d8d2;
  border-radius: 18px;
  background: #eff7f5;
}
.icon {
  flex: none;
  width: 56px;
  height: 56px;
  border-radius: 16px;
  background: var(--mp-color-surface);
  display: flex;
  align-items: center;
  justify-content: center;
}
.icon svg {
  width: 32px;
  height: 32px;
  fill: none;
  stroke: var(--mp-color-primary);
  stroke-width: 1.6;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.text {
  flex: 3 1 220px;
  min-width: 0;
  word-break: keep-all;
}
.label {
  font-size: var(--mp-font-xs);
  font-weight: 700;
  color: var(--mp-color-primary-strong);
}
h2 {
  margin: 2px 0 0;
  font-size: 34px;
  font-weight: 800;
  color: #164e4a;
}
.line1 {
  margin: var(--mp-space-2) 0 0;
  font-size: var(--mp-font-md);
  line-height: 1.6;
}
.basis {
  list-style: none;
  margin: var(--mp-space-2) 0 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.basis li {
  padding: 2px 10px;
  border-radius: var(--mp-radius-pill);
  background: var(--mp-color-surface);
  border: 1px solid #b5d8d2;
  font-size: var(--mp-font-xs);
  font-weight: 700;
  color: var(--mp-color-primary-strong);
}
.line2 {
  margin: 6px 0 0;
  font-size: var(--mp-font-sm);
  line-height: 1.6;
  color: var(--mp-gray-700);
}
.actions {
  flex: 1 1 220px;
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-2);
}
.go,
.switch {
  min-height: 48px;
  padding: 0 18px;
  border-radius: 12px;
  font-size: var(--mp-font-md);
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  cursor: pointer;
}
.go {
  border: none;
  background: var(--mp-color-primary);
  color: var(--mp-color-on-primary);
}
.go svg {
  width: 16px;
  height: 16px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
}
.switch {
  min-height: 42px;
  border: 1px solid #b5d8d2;
  background: var(--mp-color-surface);
  color: var(--mp-color-primary-strong);
  font-size: var(--mp-font-sm);
}
</style>
