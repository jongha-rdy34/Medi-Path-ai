<script setup lang="ts">
import { computed, ref } from 'vue'

import { answersText, MAX_MESSAGE } from '../stores/answers'
import { useTriageStore } from '../stores/triage'
import FollowUpQuestions from './FollowUpQuestions.vue'
import ProgressSteps from './ProgressSteps.vue'

const store = useTriageStore()
const draft = ref('')
const answering = computed(() => store.questions.length > 0)
// While answering, the typed text follows the picked answers in one message (MAX_MESSAGE chars).
const draftLimit = computed(() => {
  const picked = answersText(store.questions, store.answers)
  return picked ? Math.max(0, MAX_MESSAGE - picked.length - 3) : MAX_MESSAGE
})

async function submit() {
  const text = draft.value
  draft.value = ''
  if (answering.value) await store.sendAnswers(text)
  else await store.send(text)
}
</script>

<template>
  <section class="chat">
    <p v-if="store.chat.length === 0" class="hint">
      어디가 어떻게 불편한지 편하게 적어 주세요. 예: "어제부터 열이 나고 기침과 가래가 나와요"
    </p>
    <ol class="lines">
      <li v-for="(line, i) in store.chat" :key="i" :class="line.from">{{ line.text }}</li>
    </ol>
    <FollowUpQuestions
      v-if="answering"
      :questions="store.questions"
      :answers="store.answers"
      :disabled="store.busy"
      @toggle="store.toggleAnswer"
    />
    <form @submit.prevent="submit()">
      <textarea
        v-model="draft"
        :maxlength="draftLimit"
        rows="3"
        aria-label="증상 입력"
        :placeholder="answering ? '더 알려 주실 내용이 있으면 적어 주세요(선택)' : '증상을 입력하세요'"
      />
      <button type="submit" :disabled="store.busy || (!answering && !draft.trim())">
        {{ answering ? '답변 보내기' : '보내기' }}
      </button>
    </form>
    <ProgressSteps v-if="store.busy" :step="store.step" :slow="store.slow" />
    <p v-if="store.error" class="error" role="status">
      {{ store.error }}
      <button v-if="store.canRetry" type="button" data-test="retry" @click="store.retry()">다시 시도</button>
    </p>
  </section>
</template>

<style scoped>
.chat {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.lines {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.lines li {
  padding: 10px 12px;
  border-radius: 12px;
  max-width: 85%;
}
.user {
  align-self: flex-end;
  background: #2f6fde;
  color: #fff;
}
.assistant {
  align-self: flex-start;
  background: #f1f3f6;
}
form {
  display: flex;
  gap: 8px;
}
textarea {
  flex: 1;
  font: inherit;
  padding: 8px;
  border-radius: 8px;
  border: 1px solid #ccc;
  resize: vertical;
}
button {
  font: inherit;
  padding: 8px 14px;
  border-radius: 8px;
  border: 1px solid #2f6fde;
  background: #fff;
  color: #2f6fde;
}
form button {
  background: #2f6fde;
  color: #fff;
}
.hint,
.error {
  color: #555;
  font-size: 14px;
}
</style>
