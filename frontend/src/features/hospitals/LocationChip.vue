<script setup lang="ts">
// Header chip: "서울 강남구" once the location is known, otherwise a button that asks for it.
// The browser asks for permission only after a press, or silently if it was allowed before.
import { computed, onMounted } from 'vue'

import { useMyLocation } from './myLocation'

const { state, request, restore } = useMyLocation()

const text = computed(() => {
  if (state.status === 'asking') return '위치 확인 중…'
  if (state.status === 'ready') return state.label
  if (state.status === 'denied') return '위치 권한 필요'
  return '내 위치 설정'
})
const ariaLabel = computed(() =>
  state.status === 'ready' ? `현재 위치 ${state.label}, 눌러서 다시 찾기` : undefined,
)

onMounted(restore)
</script>

<template>
  <div class="location">
    <button
      type="button"
      :class="['chip', { set: state.status === 'ready' }]"
      data-test="location-chip"
      :aria-label="ariaLabel"
      :disabled="state.status === 'asking'"
      :title="state.message || undefined"
      @click="request"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        <path d="M12 21s7-6.2 7-12a7 7 0 1 0-14 0c0 5.8 7 12 7 12z" />
        <circle cx="12" cy="9" r="2.5" />
      </svg>
      <span>{{ text }}</span>
    </button>
    <span class="mp-sr-only" role="status" data-test="location-status">{{ state.message }}</span>
  </div>
</template>

<style scoped>
.chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: var(--mp-touch-min);
  padding: 0 var(--mp-space-3);
  border: 1px solid var(--mp-color-border);
  border-radius: var(--mp-radius-pill);
  background: var(--mp-color-surface);
  color: var(--mp-color-primary);
  font-size: var(--mp-font-sm);
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
}
.chip.set {
  border-color: transparent;
  background: transparent;
  color: var(--mp-color-text-muted);
  font-weight: 500;
}
.chip:hover:not(:disabled) {
  color: var(--mp-color-primary-strong);
}
.chip:disabled {
  cursor: progress;
}
svg {
  width: 16px;
  height: 16px;
  flex: none;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
}
</style>
