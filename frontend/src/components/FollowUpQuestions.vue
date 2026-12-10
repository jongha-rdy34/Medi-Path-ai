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
  gap: 12px;
}
.question {
  margin: 0;
  padding: 12px;
  border: 1px solid #d5dae1;
  border-radius: 12px;
}
legend {
  padding: 0 4px;
  font-weight: 600;
}
.hint {
  margin: 0 0 8px;
  font-size: 14px;
  color: #555;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.chip {
  font: inherit;
  min-height: 44px;
  padding: 8px 14px;
  border-radius: 999px;
  border: 1px solid #2f6fde;
  background: #fff;
  color: #2f6fde;
}
.chip[aria-pressed='true'] {
  background: #2f6fde;
  color: #fff;
}
</style>
