<script setup lang="ts">
// Hospitals of a department the user picked directly: no diseases, no AI text, no likelihoods.
import type { DepartmentOption } from '../features/hospitals/departments'
import HospitalFinder from '../features/hospitals/HospitalFinder.vue'

defineProps<{ department: DepartmentOption }>()
defineEmits<{ back: [] }>()
</script>

<template>
  <section class="department-hospitals" aria-labelledby="department-title">
    <div class="top">
      <div>
        <button type="button" class="back" data-test="back" @click="$emit('back')">← 처음으로</button>
        <h2 id="department-title">{{ department.name }} 주변 병원</h2>
      </div>
      <p class="notice" role="note" data-test="department-notice">
        선택한 진료과의 주변 병원입니다. 가슴 통증·호흡곤란 같은 위급 증상이 있으면 바로
        <a href="tel:119">119</a>에 연락하세요.
      </p>
    </div>
    <HospitalFinder :department="department.code" map-first />
  </section>
</template>

<style scoped>
.department-hospitals {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-3);
}
.top {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--mp-space-3);
}
h2 {
  margin: 0;
  font-size: 28px;
  font-weight: 800;
  letter-spacing: -0.01em;
}
@media (max-width: 759px) {
  h2 {
    font-size: 22px;
  }
  .notice {
    padding: var(--mp-space-2) var(--mp-space-3);
    font-size: var(--mp-font-xs);
  }
}
.notice {
  max-width: 560px;
  margin: 0;
  padding: var(--mp-space-3);
  border: 1px solid var(--mp-color-notice-border);
  border-radius: var(--mp-radius-md);
  background: var(--mp-color-notice-bg);
  color: var(--mp-color-notice-text);
  font-size: var(--mp-font-sm);
}
.notice a {
  color: var(--mp-color-danger);
  font-weight: 800;
}
.back {
  align-self: flex-start;
  min-height: var(--mp-touch-min);
  padding: var(--mp-space-2) 0;
  border: none;
  background: none;
  color: var(--mp-color-primary);
  font-weight: 600;
  cursor: pointer;
}
</style>
