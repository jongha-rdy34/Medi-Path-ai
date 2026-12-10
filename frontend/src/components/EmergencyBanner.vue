<script setup lang="ts">
import type { EmergencyNotice } from '../api/types'

defineProps<{ notice: EmergencyNotice }>()

const EGEN_URL = 'https://www.e-gen.or.kr/'
</script>

<template>
  <section class="emergency" role="alert" data-test="emergency-banner">
    <p class="message">
      <svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        <path d="M12 2 1 21h22L12 2zm1 15h-2v2h2v-2zm0-8h-2v6h2V9z" />
      </svg>
      <strong>{{ notice.message }}</strong>
    </p>
    <ul>
      <li v-for="reason in notice.reasons" :key="reason">{{ reason }}</li>
    </ul>
    <div class="actions">
      <a class="call" :href="`tel:${notice.call_number}`">{{ notice.call_number }}에 전화하기</a>
      <!-- 응급의료포털(e-gen). 응급실 찾기 상세 주소는 이 세션에서 확인하지 못해 메인 주소를 씁니다(미검증). -->
      <a class="egen" data-test="egen-link" :href="EGEN_URL" target="_blank" rel="noopener">가까운 응급실 찾기</a>
    </div>
  </section>
</template>

<style scoped>
.emergency {
  background: var(--mp-color-danger);
  color: var(--mp-color-on-danger);
  padding: var(--mp-space-4);
  border-radius: var(--mp-radius-lg);
  box-shadow: var(--mp-shadow-1);
}
.message {
  display: flex;
  gap: var(--mp-space-2);
  align-items: flex-start;
  margin: 0;
  font-size: var(--mp-font-lg);
  line-height: 1.4;
}
.icon {
  flex: none;
  width: 26px;
  height: 26px;
  fill: currentColor;
}
.emergency ul {
  margin: var(--mp-space-2) 0 var(--mp-space-4);
  padding-left: var(--mp-space-5);
  font-size: var(--mp-font-sm);
}
.actions {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-2);
}
.call,
.egen {
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--mp-radius-md);
  font-weight: 800;
  text-decoration: none;
}
/* 119 is the biggest thing on the screen. */
.call {
  min-height: 60px;
  font-size: var(--mp-font-xl);
  background: var(--mp-color-on-danger);
  color: var(--mp-color-danger);
}
.egen {
  min-height: var(--mp-touch-min);
  font-size: var(--mp-font-md);
  color: var(--mp-color-on-danger);
  border: 2px solid var(--mp-color-on-danger);
}
.call:focus-visible,
.egen:focus-visible {
  outline: 3px solid var(--mp-color-on-danger);
  outline-offset: 2px;
}
@media (min-width: 768px) {
  .actions {
    flex-direction: row;
  }
  .call,
  .egen {
    flex: 1;
  }
}
</style>
