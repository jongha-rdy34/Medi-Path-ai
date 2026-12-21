<script setup lang="ts">
// Hospitals of a department the user picked directly: no diseases, no AI text, no likelihoods.
// Same structure as the result screen (design 2026-12-21): department card, then the finder.
import type { DepartmentOption } from '../features/hospitals/departments'
import HospitalFinder from '../features/hospitals/HospitalFinder.vue'
import DepartmentCard from './DepartmentCard.vue'
import { DEPARTMENT_DETAILS } from './departmentDetails'

defineProps<{ department: DepartmentOption }>()
defineEmits<{ back: [] }>()
</script>

<template>
  <section class="department-hospitals" aria-labelledby="department-title">
    <div class="top">
      <div>
        <button type="button" class="back" data-test="back" @click="$emit('back')">← 처음으로</button>
        <h2 id="department-title">진료과로 병원 찾기</h2>
      </div>
      <p class="notice" role="note" data-test="department-notice">
        선택한 진료과의 주변 병원입니다. 가슴 통증·호흡곤란 같은 위급 증상이 있으면 바로
        <a href="tel:119">119</a>에 연락하세요.
      </p>
    </div>
    <DepartmentCard
      label="선택한 진료과"
      :code="department.code"
      :name="department.name"
      :line1="
        DEPARTMENT_DETAILS[department.code]
          ? `${DEPARTMENT_DETAILS[department.code]!.desc} 같은 증상을 진료해요.`
          : `${department.name} 진료를 하는 주변 병원을 보여 드려요.`
      "
      line2="어느 진료과로 가야 할지 모르겠다면 처음 화면에서 증상을 입력해 보세요."
      switchable
      @switch="$emit('back')"
    />
    <section id="nearby-hospitals" class="nearby" aria-labelledby="nearby-title">
      <h3 id="nearby-title" class="nearby-title">주변 {{ department.name }}</h3>
      <HospitalFinder :department="department.code" :department-name="department.name" />
    </section>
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
.nearby {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-3);
  scroll-margin-top: var(--mp-space-4);
}
.nearby-title {
  margin: var(--mp-space-2) 0 0;
  font-size: 22px;
  font-weight: 800;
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
