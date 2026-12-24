<script setup lang="ts">
import type { CautionNotice } from '../api/types'

// Caution tier (contract 0.11.0/0.12.0, user decisions 2026-12-24): weaker than the emergency
// banner. urgent (check now) is red-bordered and announced; soon stays the yellow notice.
defineProps<{ notice: CautionNotice }>()
</script>

<template>
  <section
    :class="['caution', notice.level]"
    :role="notice.level === 'urgent' ? 'alert' : 'status'"
    :data-level="notice.level"
    data-test="caution-banner"
  >
    <p class="title"><strong>{{ notice.title }}</strong></p>
    <p class="message">{{ notice.message }}</p>
    <ul class="reasons">
      <li v-for="r in notice.reasons" :key="r.disease_id" data-test="caution-reason">
        {{ r.reason }}
        <p v-if="r.advice" class="advice" data-test="caution-advice">{{ r.advice }}</p>
      </li>
    </ul>
    <details v-for="g in notice.guidance" :key="g.key" class="guidance" data-test="caution-guidance" open>
      <summary>{{ g.title }}</summary>
      <ol>
        <li v-for="step in g.steps" :key="step">{{ step }}</li>
      </ol>
      <p class="go-er">{{ g.go_er }}</p>
    </details>
  </section>
</template>

<style scoped>
.caution {
  background: var(--mp-color-notice-bg);
  border: 1px solid var(--mp-color-notice-border);
  color: var(--mp-color-notice-text);
  padding: var(--mp-space-4);
  border-radius: var(--mp-radius-lg);
}
.caution.urgent {
  background: var(--mp-color-surface);
  border: 2px solid var(--mp-color-danger);
  color: var(--mp-color-text);
}
.caution.urgent .title {
  color: var(--mp-color-danger-strong);
}
.title {
  margin: 0;
  font-size: var(--mp-font-lg);
}
.message {
  margin: var(--mp-space-2) 0;
  font-size: var(--mp-font-sm);
}
.reasons {
  margin: 0;
  padding-left: var(--mp-space-5);
  font-size: var(--mp-font-sm);
}
.advice {
  margin: var(--mp-space-1) 0 var(--mp-space-2);
  font-weight: 700;
}
.guidance {
  margin-top: var(--mp-space-3);
  font-size: var(--mp-font-sm);
}
.guidance summary {
  font-weight: 700;
  cursor: pointer;
}
.guidance ol {
  margin: var(--mp-space-2) 0;
  padding-left: var(--mp-space-5);
}
.go-er {
  margin: 0;
  font-weight: 700;
}
</style>
