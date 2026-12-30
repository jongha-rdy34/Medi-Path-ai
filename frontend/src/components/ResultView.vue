<script setup lang="ts">
import type { Likelihood, TriageResult } from '../api/types'
import CautionBanner from './CautionBanner.vue'
import DepartmentCard from './DepartmentCard.vue'
import EmergencyBanner from './EmergencyBanner.vue'
import HospitalFinder from '../features/hospitals/HospitalFinder.vue'
import NearbyEmergencyRooms from '../features/hospitals/NearbyEmergencyRooms.vue'
import MedicalDisclaimer from './MedicalDisclaimer.vue'
import ResultFeedback from './ResultFeedback.vue'

const props = defineProps<{ result: TriageResult }>()
// Users see a likelihood label, never a percentage (2026-11-15). The backend picks the label.
const LABELS: Record<Likelihood, string> = {
  high: '가능성 높음',
  medium: '가능성 보통',
  low: '가능성 낮음',
}
const department = props.result.recommended_departments[0]
// Design 2026-12-21: the department card leads (summary reason and basis symptoms when the
// contract 0.10.0 summary is there), then the diseases, then the same hospital finder as the
// department page.
const summary = props.result.department_summary
const reason = summary?.reason ?? department?.reason ?? ''
const basis = summary?.symptoms.map((s) => s.name_ko) ?? []
const caution = !props.result.emergency && props.result.caution ? props.result.caution_notice ?? null : null
</script>

<template>
  <div class="result">
    <EmergencyBanner v-if="result.emergency && result.emergency_notice" :notice="result.emergency_notice" />
    <!-- Emergency (design 2026-12-21): 119 first, then the nearby ER finder; the diseases are only
         a folded reference below, since the action now is 119 or the ER, not a department visit. -->
    <NearbyEmergencyRooms v-if="result.emergency" />
    <!-- Caution tier (contract 0.11.0): never with an emergency; above the department card.
         urgent (0.12.0): the nearby ER finder comes next, before the department card. -->
    <CautionBanner v-if="caution" :notice="caution" />
    <NearbyEmergencyRooms v-if="caution?.level === 'urgent'" />
    <details v-if="result.emergency && (result.predictions.length || result.explanation)" class="mp-card reference" data-test="emergency-reference">
      <summary>참고: 가능성 있는 질환과 설명 보기</summary>
      <ul v-if="result.predictions.length" class="predictions">
        <li v-for="p in result.predictions" :key="p.disease_id" data-test="prediction">
          <span class="name">{{ p.disease_name_ko }}</span>
          <span v-if="p.likelihood" :class="['likelihood', p.likelihood]" data-test="likelihood">
            {{ LABELS[p.likelihood] }}
          </span>
        </li>
      </ul>
      <p v-if="result.explanation" class="reference-text">{{ result.explanation }}</p>
    </details>

    <DepartmentCard
      v-if="department && !result.emergency"
      label="권장 진료과"
      :code="department.code"
      :name="department.name_ko"
      :line1="reason"
      :line2="result.explanation"
      :symptoms="basis"
    />

    <!-- Empty when no symptom was found (contract 0.9.0): only the department is shown. -->
    <section v-if="result.predictions.length && !result.emergency" class="mp-card" data-test="predictions">
      <h2>가능성 있는 질환</h2>
      <p v-if="result.order_adjusted" class="order-adjusted" data-test="order-adjusted">
        국내 발생 빈도를 반영해 순서를 조정했습니다.
      </p>
      <ul class="predictions">
        <li v-for="p in result.predictions" :key="p.disease_id" data-test="prediction">
          <span class="name">{{ p.disease_name_ko }}</span>
          <span v-if="p.likelihood" :class="['likelihood', p.likelihood]" data-test="likelihood">
            {{ LABELS[p.likelihood] }}
          </span>
          <p v-if="p.name_notice" class="note" data-test="name-notice">{{ p.name_notice }}</p>
          <p v-if="p.note" class="note" data-test="prediction-note">{{ p.note }}</p>
        </li>
      </ul>
      <p class="disclaimer-short" data-test="disclaimer-short">의학적 진단이 아니며 정확한 판단은 의료진에게 받아야 합니다.</p>
    </section>

    <!-- Emergency (decision A, 2026-11-12): no hospital list; the banner offers 119 and the e-gen ER finder. -->
    <section v-if="department && !result.emergency" id="nearby-hospitals" class="nearby" aria-labelledby="nearby-title">
      <h2 id="nearby-title" class="nearby-title">주변 {{ department.name_ko }}</h2>
      <HospitalFinder :department="department.code" :department-name="department.name_ko" />
    </section>

    <!-- Feedback (D): not on an emergency result, where the only action is 119 / the ER. -->
    <ResultFeedback v-if="!result.emergency" :session-id="result.session_id" />

    <MedicalDisclaimer :text="result.disclaimer" />
  </div>
</template>

<style scoped>
.disclaimer-short {
  margin: var(--mp-space-2) 0 0;
  font-size: var(--mp-font-xs);
  color: var(--mp-color-text-muted);
}
.result {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-4);
}
h2 {
  font-size: var(--mp-font-md);
  margin: 0 0 var(--mp-space-3);
}
section p {
  margin: 0;
}
.reference summary {
  cursor: pointer;
  font-size: var(--mp-font-md);
  font-weight: 700;
}
.reference .predictions {
  margin-top: var(--mp-space-3);
}
.reference-text {
  margin-top: var(--mp-space-3);
  font-size: var(--mp-font-sm);
  color: var(--mp-gray-700);
  line-height: 1.6;
}
.predictions {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
}
.predictions li {
  display: grid;
  grid-template-columns: 1fr auto;
  align-items: center;
  gap: var(--mp-space-2);
  padding: var(--mp-space-3) 0;
  border-top: 1px solid var(--mp-color-border);
}
.predictions li:first-child {
  border-top: none;
  padding-top: 0;
}
.predictions li:last-child {
  padding-bottom: 0;
}
.name {
  font-size: var(--mp-font-lg);
  font-weight: 600;
}
.note {
  grid-column: 1 / -1;
  font-size: var(--mp-font-xs);
  color: var(--mp-color-notice-text);
  background: var(--mp-color-notice-bg);
  border-radius: var(--mp-radius-sm);
  padding: var(--mp-space-2);
}
.likelihood {
  justify-self: end;
  font-size: var(--mp-font-xs);
  font-weight: 700;
  padding: var(--mp-space-1) var(--mp-space-3);
  border-radius: var(--mp-radius-pill);
  white-space: nowrap;
}
.likelihood.high {
  color: var(--mp-color-on-primary);
  background: var(--mp-color-primary);
}
.likelihood.medium {
  color: var(--mp-color-primary-strong);
  background: var(--mp-color-primary-soft);
}
.likelihood.low {
  color: var(--mp-gray-700);
  background: var(--mp-gray-100);
}
.order-adjusted {
  margin: 0 0 var(--mp-space-2);
  font-size: var(--mp-font-xs);
  color: var(--mp-color-text-muted);
}
/* The recommended department is the main takeaway of the result. */
.department {
  background: var(--mp-color-primary-soft);
  border-color: transparent;
}
.department h2 {
  font-size: var(--mp-font-sm);
  font-weight: 600;
  color: var(--mp-color-primary-strong);
}
.department-name {
  display: block;
  margin-top: var(--mp-space-1);
  font-size: var(--mp-font-xl);
  font-weight: 800;
  color: var(--mp-color-text);
}
</style>
