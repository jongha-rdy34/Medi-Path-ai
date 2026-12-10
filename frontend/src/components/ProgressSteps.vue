<script setup lang="ts">
// Progress shown right after sending (SPEC 1: results p95 < 10 s, progress immediately).
// The backend answers in one request, so steps advance on a timer (stores/triage.ts).
import type { Step } from '../stores/triage'

defineProps<{ step: Step; slow?: boolean }>()

const steps: { id: Step; label: string }[] = [
  { id: 'extract', label: '증상 정리 중' },
  { id: 'analyze', label: '질환 분석 중' },
  { id: 'done', label: '결과' },
]
</script>

<template>
  <div class="progress-box" aria-live="polite" data-test="progress">
    <ol class="progress">
      <li
        v-for="(s, i) in steps"
        :key="s.id"
        :aria-current="s.id === step ? 'step' : undefined"
        :class="{ active: s.id === step, done: steps.findIndex((x) => x.id === step) > i }"
      >
        {{ s.label }}
      </li>
    </ol>
    <p v-if="slow" class="slow-note" data-test="slow-note">응답이 평소보다 늦어지고 있어요. 잠시만 기다려 주세요.</p>
  </div>
</template>

<style scoped>
.progress-box {
  padding: var(--mp-space-3) var(--mp-space-4);
  background: var(--mp-color-surface);
  border: 1px solid var(--mp-color-border);
  border-radius: var(--mp-radius-lg);
}
.progress {
  counter-reset: step;
  list-style: none;
  display: flex;
  justify-content: space-between;
  gap: var(--mp-space-2);
  padding: 0;
  margin: 0;
  font-size: var(--mp-font-sm);
  color: var(--mp-color-text-muted);
}
.progress li {
  display: flex;
  align-items: center;
  gap: var(--mp-space-2);
}
/* Step number drawn by CSS so the step text stays the label only. */
.progress li::before {
  counter-increment: step;
  content: counter(step);
  display: inline-grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  border: 1px solid var(--mp-gray-300);
  font-size: var(--mp-font-xs);
  font-weight: 700;
}
.done::before {
  background: var(--mp-color-primary-soft);
  border-color: var(--mp-color-primary-soft);
  color: var(--mp-color-primary-strong);
}
.active {
  color: var(--mp-color-primary);
  font-weight: 700;
}
.active::before {
  background: var(--mp-color-primary);
  border-color: var(--mp-color-primary);
  color: var(--mp-color-on-primary);
}
.slow-note {
  margin: var(--mp-space-2) 0 0;
  font-size: var(--mp-font-xs);
  color: var(--mp-color-text-muted);
}
</style>
