<script setup lang="ts">
// One card per follow-up question. Choices are toggle buttons (aria-pressed); nothing is sent
// until the chat form's "답변 보내기" button.
import type { FollowUpQuestion } from '../api/types'
import type { Answers } from '../stores/answers'

defineProps<{ questions: FollowUpQuestion[]; answers: Answers; disabled: boolean }>()
defineEmits<{ toggle: [question: FollowUpQuestion, choice: string] }>()
</script>

<template>
  <div class="questions">
    <fieldset
      v-for="q in questions"
      :key="q.question_id"
      class="question"
      data-test="question"
      :aria-describedby="q.multi ? `hint-${q.question_id}` : undefined"
    >
      <legend>{{ q.text }}</legend>
      <p v-if="q.multi" :id="`hint-${q.question_id}`" class="hint">여러 개 고를 수 있어요</p>
      <p v-else-if="!q.choices?.length" class="hint">아래 입력창에 적어 주세요</p>
      <div v-if="q.choices?.length" class="chips">
        <button
          v-for="c in q.choices"
          :key="c"
          type="button"
          class="chip"
          :aria-pressed="(answers[q.question_id] ?? []).includes(c)"
          :disabled="disabled"
          @click="$emit('toggle', q, c)"
        >
          {{ c }}
        </button>
      </div>
    </fieldset>
  </div>
</template>

<style scoped>
.questions {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-3);
}
.question {
  margin: 0;
  padding: var(--mp-space-4);
  background: var(--mp-color-surface);
  border: 1px solid var(--mp-color-border);
  border-radius: var(--mp-radius-lg);
  box-shadow: var(--mp-shadow-1);
  min-width: 0;
}
/* A floated legend sits inside the card like a title instead of cutting its border. */
legend {
  float: left;
  width: 100%;
  padding: 0;
  margin-bottom: var(--mp-space-2);
  font-weight: 700;
  font-size: var(--mp-font-md);
}
legend + * {
  clear: both;
}
.hint {
  margin: 0 0 var(--mp-space-2);
  font-size: var(--mp-font-sm);
  color: var(--mp-color-text-muted);
}
.chips {
  clear: both;
  display: flex;
  flex-wrap: wrap;
  gap: var(--mp-space-2);
}
.chip {
  min-height: var(--mp-touch-min);
  padding: var(--mp-space-2) var(--mp-space-4);
  border-radius: var(--mp-radius-pill);
  border: 1px solid var(--mp-gray-300);
  background: var(--mp-color-surface);
  color: var(--mp-color-text);
  cursor: pointer;
}
.chip:hover:not(:disabled) {
  border-color: var(--mp-color-primary);
}
/* Picked: filled, with a check mark so the state does not rely on color alone. */
.chip[aria-pressed='true'] {
  background: var(--mp-color-primary);
  border-color: var(--mp-color-primary);
  color: var(--mp-color-on-primary);
  font-weight: 600;
}
.chip[aria-pressed='true']::before {
  content: '✓ ';
}
.chip:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
</style>
