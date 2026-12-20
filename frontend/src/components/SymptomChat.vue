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

// Quick symptom chips on the first screen: each adds its word to the text box. No 치통: the model
// has no dental diseases, so it led straight to TS_1 (PR #72 review).
const QUICK_SYMPTOMS = ['열', '기침', '콧물', '두통', '복통', '어지러움', '관절 통증']
function addSymptom(word: string) {
  const next = draft.value.trim() ? `${draft.value.trim()}, ${word}` : word
  if (next.length <= draftLimit.value) draft.value = next
}

async function submit() {
  const text = draft.value
  draft.value = ''
  if (answering.value) await store.sendAnswers(text)
  else await store.send(text)
}
</script>

<template>
  <section class="chat" aria-label="증상 대화">
    <ol v-if="store.chat.length" class="lines">
      <li v-for="(line, i) in store.chat" :key="i" :class="['bubble', line.from]">
        <span class="mp-sr-only">{{ line.from === 'user' ? '내 메시지:' : 'MediPath:' }}</span>
        {{ line.text }}
      </li>
    </ol>
    <FollowUpQuestions
      v-if="answering"
      :questions="store.questions"
      :answers="store.answers"
      :disabled="store.busy"
      @toggle="store.toggleAnswer"
    />
    <ProgressSteps v-if="store.busy" :step="store.step" :slow="store.slow" />
    <p v-if="store.error" class="error" role="status">
      {{ store.error }}
      <button v-if="store.canRetry" type="button" class="mp-button mp-button--secondary" data-test="retry" @click="store.retry()">
        다시 시도
      </button>
    </p>
    <form :class="['composer', { sticky: store.chat.length > 0 }]" @submit.prevent="submit()">
      <textarea
        v-model="draft"
        :maxlength="draftLimit"
        rows="3"
        aria-label="증상 입력"
        :placeholder="answering ? '더 알려 주실 내용이 있으면 적어 주세요(선택)' : '증상을 입력하세요. 예: 어제부터 열이 나고 기침과 가래가 나와요'"
      />
      <div class="actions">
        <button type="submit" class="mp-button mp-button--primary send" :disabled="store.busy || (!answering && !draft.trim())">
          {{ answering ? '답변 보내기' : '보내기' }}
          <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
        </button>
      </div>
    </form>
    <ul v-if="store.chat.length === 0" class="quick-symptoms" aria-label="자주 쓰는 증상">
      <li v-for="word in QUICK_SYMPTOMS" :key="word">
        <button type="button" data-test="symptom-chip" @click="addSymptom(word)">+ {{ word }}</button>
      </li>
    </ul>
    <ul v-if="store.chat.length === 0" class="start-notices" data-test="start-notices">
      <li class="urgent">
        가슴 통증, 숨이 참, 의식이 흐림처럼 위급해 보이면 입력하지 말고 바로
        <a href="tel:119">119</a>에 전화하세요.
      </li>
      <li>
        입력한 문장은 증상 분석을 위해 AI(Google Gemini)로 보내지며, 동의 없이 원문은 저장하지 않습니다.
        이름·연락처·주소 같은 개인정보는 적지 마세요.
      </li>
    </ul>
  </section>
</template>

<style scoped>
.quick-symptoms {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: var(--mp-space-2);
}
.quick-symptoms button {
  min-height: var(--mp-touch-min);
  padding: 0 var(--mp-space-4);
  border: 1px solid var(--mp-color-border);
  border-radius: var(--mp-radius-pill);
  background: var(--mp-color-surface);
  color: var(--mp-gray-700);
  font-size: var(--mp-font-sm);
  cursor: pointer;
}
.quick-symptoms button:hover {
  border-color: var(--mp-color-primary);
  color: var(--mp-color-primary);
}
.start-notices {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-2);
  font-size: var(--mp-font-sm);
  line-height: 1.5;
  color: var(--mp-color-text-muted);
}
.start-notices .urgent {
  color: var(--mp-color-text);
}
.start-notices a {
  font-weight: 700;
  color: var(--mp-color-danger);
}
.chat {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-3);
}
.lines {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-2);
}
.bubble {
  max-width: 85%;
  padding: var(--mp-space-2) var(--mp-space-3);
  border-radius: var(--mp-radius-lg);
  font-size: var(--mp-font-md);
  overflow-wrap: anywhere;
}
.user {
  align-self: flex-end;
  background: var(--mp-color-primary);
  color: var(--mp-color-on-primary);
  border-bottom-right-radius: var(--mp-radius-sm);
}
.assistant {
  align-self: flex-start;
  background: var(--mp-color-surface);
  border: 1px solid var(--mp-color-border);
  border-bottom-left-radius: var(--mp-radius-sm);
}
.composer {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-2);
  padding: var(--mp-space-4) var(--mp-space-4) var(--mp-space-3);
  background: var(--mp-color-surface);
  border: 1px solid var(--mp-color-border);
  border-radius: 20px;
  box-shadow: 0 10px 30px rgb(15 23 42 / 7%);
}
.composer:focus-within {
  border-color: var(--mp-color-primary);
  box-shadow: var(--mp-focus-ring), 0 10px 30px rgb(15 23 42 / 7%);
}
/* Once the conversation runs, the input stays at the bottom of the screen while scrolling. */
.composer.sticky {
  position: sticky;
  bottom: var(--mp-space-2);
  z-index: 1;
  box-shadow: var(--mp-shadow-2);
}
textarea {
  width: 100%;
  min-height: 72px;
  padding: 0;
  border: none;
  background: transparent;
  font-size: var(--mp-font-md);
  line-height: 1.6;
  resize: none;
}
textarea:focus-visible {
  outline: none;
}
.actions {
  display: flex;
  justify-content: flex-end;
}
.send {
  min-width: 104px;
  border-radius: 12px;
}
.send svg {
  width: 16px;
  height: 16px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2.2;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.error {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--mp-space-2);
  margin: 0;
  padding: var(--mp-space-3);
  border-radius: var(--mp-radius-md);
  background: var(--mp-color-notice-bg);
  color: var(--mp-color-notice-text);
  font-size: var(--mp-font-sm);
}
</style>
