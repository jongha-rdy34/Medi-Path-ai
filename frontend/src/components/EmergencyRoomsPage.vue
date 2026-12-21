<script setup lang="ts">
// "실시간 응급실" from the first screen (design 2026-12-21): the nearby ER finder without a symptom
// analysis. 119 comes first; when the bed data cannot be shown (the finder hides itself on 503),
// the page says where to look instead of going blank. Kept next to DepartmentHospitals.vue: the
// pages live in components/, the ER finder they show lives in features/hospitals/.
import { ref } from 'vue'

import NearbyEmergencyRooms from '../features/hospitals/NearbyEmergencyRooms.vue'

defineEmits<{ back: [] }>()
const unavailable = ref(false)
</script>

<template>
  <section class="er-page" aria-labelledby="er-page-title">
    <button type="button" class="back" data-test="back" @click="$emit('back')">← 처음으로</button>
    <div class="head">
      <span class="icon" aria-hidden="true">
        <svg viewBox="0 0 24 24"><path d="M3 21h18M5 21V8l7-4 7 4v13M10 21v-5h4v5M12 8v4M10 10h4" /></svg>
      </span>
      <div>
        <h1 id="er-page-title">실시간 응급실</h1>
        <p>가까운 응급실과 지금 남은 병상을 보여 드려요. 병상 수는 병원이 입력한 값이라 출발 전에 전화로 확인하세요.</p>
      </div>
    </div>
    <div class="note" role="note">
      <span>의식이 없거나 숨쉬기 힘들거나 심한 가슴 통증이 있으면 응급실을 찾기 전에 먼저 119에 전화하세요.</span>
      <a class="call" href="tel:119">119에 전화하기</a>
      <a class="portal" href="https://www.e-gen.or.kr/" target="_blank" rel="noopener" data-test="egen-link">응급의료포털</a>
    </div>
    <p v-if="unavailable" class="unavailable" role="status" data-test="er-unavailable">
      지금은 응급실 병상 정보를 불러올 수 없어요. 응급의료포털에서 가까운 응급실을 확인하거나, 위급하면 119에 전화하세요.
    </p>
    <NearbyEmergencyRooms v-else @hidden="unavailable = true" />
  </section>
</template>

<style scoped>
.er-page {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-4);
}
.back {
  align-self: flex-start;
  min-height: var(--mp-touch-min);
  padding: 0;
  border: none;
  background: none;
  color: var(--mp-color-primary);
  font-size: var(--mp-font-sm);
  font-weight: 700;
  cursor: pointer;
}
.head {
  display: flex;
  align-items: center;
  gap: var(--mp-space-4);
}
.icon {
  flex: none;
  width: 52px;
  height: 52px;
  border-radius: 14px;
  background: var(--mp-color-danger);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
}
.icon svg {
  width: 28px;
  height: 28px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}
h1 {
  margin: 0;
  font-size: 28px;
  font-weight: 800;
  color: #7f1d1d;
}
.head p {
  margin: 4px 0 0;
  font-size: var(--mp-font-sm);
  color: #7c5a57;
  word-break: keep-all;
}
.note {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--mp-space-3);
  padding: 14px 18px;
  border: 1px solid #fecaca;
  border-radius: 14px;
  background: #fef2f2;
  color: #991b1b;
  font-weight: 600;
  word-break: keep-all;
}
.note > span {
  flex: 1 1 240px;
}
.call,
.portal {
  min-height: 44px;
  padding: 0 16px;
  border-radius: 12px;
  font-weight: 800;
  text-decoration: none;
  display: inline-flex;
  align-items: center;
}
.call {
  background: var(--mp-color-danger);
  color: var(--mp-color-on-danger);
}
.portal {
  border: 1px solid #f3b8b1;
  background: #fff;
  color: #9f1c1c;
}
.unavailable {
  margin: 0;
  padding: var(--mp-space-4);
  border: 1px solid var(--mp-color-border);
  border-radius: 14px;
  background: var(--mp-color-surface);
  word-break: keep-all;
}
@media (max-width: 600px) {
  .icon {
    display: none;
  }
  h1 {
    font-size: 24px;
  }
  .note .call,
  .note .portal {
    flex: 1;
    justify-content: center;
  }
}
</style>
