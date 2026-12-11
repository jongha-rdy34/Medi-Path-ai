<script setup lang="ts">
defineProps<{ text?: string }>()
</script>

<template>
  <p class="disclaimer" data-test="disclaimer">
    {{ text ?? '이 결과는 의학적 진단이 아니며 참고용 안내입니다. 정확한 진단과 치료는 의료진에게 받으세요.' }}
  </p>
</template>

<style scoped>
.disclaimer {
  margin: 0;
  padding-top: var(--mp-space-3);
  border-top: 1px solid var(--mp-color-border);
  font-size: var(--mp-font-xs);
  line-height: 1.5;
  color: var(--mp-color-text-muted);
}
</style>
