<script setup lang="ts">
// Result feedback (D, 2026-12-11): "도움이 됐나요?" 1-5, optional visited department and app
// opinion. After 1-2 the server may ask for consent to keep the masked input text for 30 days.
// Contract: POST /api/triage/sessions/{id}/feedback and /consent (contracts/openapi.yaml 0.6.0).
import { computed, ref } from 'vue'

import { api } from '../api/client'
import type { FeedbackRequest } from '../api/types'
import { COMMON_DEPARTMENTS, MORE_DEPARTMENTS } from '../stores/departments'

const props = defineProps<{ sessionId: string }>()

const RATINGS = [
  { value: 1, label: '전혀 아니에요' },
  { value: 2, label: '별로예요' },
  { value: 3, label: '보통이에요' },
  { value: 4, label: '도움이 됐어요' },
  { value: 5, label: '아주 도움이 됐어요' },
] as const
const DEPARTMENTS = [...COMMON_DEPARTMENTS, ...MORE_DEPARTMENTS]
const PLACEHOLDER = '앱 사용 의견을 적어 주세요(증상·개인정보는 적지 마세요)'
const CONSENT_QUESTION = '입력하신 문장을 서비스 개선에 사용해도 될까요? (개인정보는 자동으로 가려집니다)'

const rating = ref<FeedbackRequest['rating'] | null>(null)
const visited = ref('')
const opinion = ref('')
const step = ref<'form' | 'consent' | 'done'>('form')
const sending = ref(false)
const failed = ref(false)
const canSend = computed(() => rating.value !== null && !sending.value)

async function submit() {
  if (rating.value === null) return
  const body: FeedbackRequest = { rating: rating.value }
  if (visited.value) body.visited_department_code = visited.value
  if (opinion.value.trim()) body.opinion = opinion.value.trim()
  sending.value = true
  failed.value = false
  try {
    const res = await api.sendFeedback(props.sessionId, body)
    step.value = res.ask_consent ? 'consent' : 'done'
  } catch {
    failed.value = true
  } finally {
    sending.value = false
  }
}

async function answerConsent(allow: boolean) {
  sending.value = true
  try {
    await api.sendConsent(props.sessionId, allow)
  } catch {
    // Nothing to retry: without an answer the text is deleted when the session expires.
  } finally {
    sending.value = false
    step.value = 'done'
  }
}
</script>

<template>
  <section class="mp-card feedback" data-test="result-feedback">
    <template v-if="step === 'form'">
      <h2 id="feedback-title">도움이 됐나요?</h2>
      <div class="ratings" role="radiogroup" aria-labelledby="feedback-title">
        <button
          v-for="r in RATINGS"
          :key="r.value"
          type="button"
          role="radio"
          :aria-checked="rating === r.value"
          :aria-label="`${r.value}점 ${r.label}`"
          :class="['rating', { selected: rating === r.value }]"
          data-test="rating"
          @click="rating = r.value"
        >
          {{ r.value }}
        </button>
      </div>
      <!-- Numbers only, so five fit on a 320px phone; the ends say what the scale means, with
           their numbers (v1.1.1: a 1 came with praise, so 1 = not helpful must be plain). -->
      <div class="scale" aria-hidden="true" data-test="scale">
        <span>1 {{ RATINGS[0].label }}</span>
        <span>5 {{ RATINGS[4].label }}</span>
      </div>

      <label class="field">
        <span>실제로 방문한 진료과 (선택)</span>
        <select v-model="visited" data-test="visited">
          <option value="">선택 안 함</option>
          <option v-for="d in DEPARTMENTS" :key="d.code" :value="d.code">{{ d.name }}</option>
        </select>
      </label>

      <label class="field">
        <span>앱 사용 의견 (선택)</span>
        <textarea v-model="opinion" :placeholder="PLACEHOLDER" maxlength="500" rows="3" data-test="opinion" />
        <small class="count">{{ opinion.length }}/500</small>
      </label>

      <p v-if="failed" class="error" role="alert" data-test="feedback-error">
        보내지 못했어요. 잠시 후 다시 시도해 주세요.
      </p>
      <button type="button" class="mp-button mp-button--primary submit" :disabled="!canSend" data-test="feedback-submit" @click="submit">
        의견 보내기
      </button>
    </template>

    <div v-else-if="step === 'consent'" class="consent" data-test="consent">
      <p>{{ CONSENT_QUESTION }}</p>
      <div class="consent-buttons">
        <button type="button" class="mp-button mp-button--primary" :disabled="sending" @click="answerConsent(true)">허용</button>
        <button type="button" class="mp-button mp-button--secondary" :disabled="sending" @click="answerConsent(false)">아니요</button>
      </div>
    </div>

    <p v-else class="thanks" data-test="feedback-thanks">의견 감사합니다. 서비스 개선에 참고하겠습니다.</p>
  </section>
</template>

<style scoped>
.feedback {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-3);
}
h2 {
  font-size: var(--mp-font-md);
  margin: 0;
}
.ratings {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: var(--mp-space-2);
}
.rating {
  min-height: 44px;
  padding: var(--mp-space-2) 0;
  font-size: var(--mp-font-lg);
  font-weight: 700;
  border: 1px solid var(--mp-color-border);
  border-radius: var(--mp-radius-sm);
  background: var(--mp-color-surface);
  color: var(--mp-color-text);
  cursor: pointer;
}
.rating.selected {
  border-color: var(--mp-color-primary);
  background: var(--mp-color-primary-soft);
  color: var(--mp-color-primary-strong);
}
.scale {
  display: flex;
  justify-content: space-between;
  margin-top: calc(-1 * var(--mp-space-2));
  font-size: var(--mp-font-sm);
  color: var(--mp-color-text-muted);
}
.field {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-1);
  font-size: var(--mp-font-sm);
}
select,
textarea {
  font: inherit;
  padding: var(--mp-space-2);
  border: 1px solid var(--mp-color-border);
  border-radius: var(--mp-radius-sm);
  width: 100%;
  box-sizing: border-box;
}
.count {
  align-self: flex-end;
  color: var(--mp-color-text-muted);
}
.error {
  margin: 0;
  color: var(--mp-color-danger);
  font-size: var(--mp-font-sm);
}
.consent p,
.thanks {
  margin: 0;
}
.consent-buttons {
  display: flex;
  gap: var(--mp-space-2);
  margin-top: var(--mp-space-3);
}
</style>
