<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'

import DepartmentHospitals from './components/DepartmentHospitals.vue'
import DepartmentQuickPick from './components/DepartmentQuickPick.vue'
import EmergencyBanner from './components/EmergencyBanner.vue'
import MedicalDisclaimer from './components/MedicalDisclaimer.vue'
import ResultView from './components/ResultView.vue'
import SymptomChat from './components/SymptomChat.vue'
import { useTriageStore } from './stores/triage'

const store = useTriageStore()

// The department view is one browser history entry, so the browser's back button (and ours,
// which calls history.back()) returns to the first screen. There is no router in this app.
function pickDepartment(code: string) {
  store.pickDepartment(code)
  if (store.stage !== 'department') return
  history.pushState({ view: 'department', code }, '')
  window.scrollTo?.(0, 0)
}

function goBack() {
  history.back()
}

function onPopState(event: PopStateEvent) {
  const state = event.state as { view?: string; code?: string } | null
  if (state?.view === 'department' && state.code) store.pickDepartment(state.code)
  else if (store.stage === 'department') store.leaveDepartment()
}

onMounted(() => window.addEventListener('popstate', onPopState))
onBeforeUnmount(() => window.removeEventListener('popstate', onPopState))
</script>

<template>
  <header class="app-header">
    <h1 class="logo">
      <svg class="mark" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        <rect width="24" height="24" rx="7" />
        <path d="M10.5 6.5h3v4h4v3h-4v4h-3v-4h-4v-3h4z" />
      </svg>
      MediPath
    </h1>
    <p class="slogan">증상에서 진료까지, 더 나은 의료 선택의 시작</p>
  </header>
  <main>
    <DepartmentHospitals
      v-if="store.stage === 'department' && store.department"
      :department="store.department"
      @back="goBack"
    />
    <template v-else-if="store.stage === 'result' && store.result">
      <ResultView :result="store.result" />
      <button type="button" class="mp-button mp-button--secondary restart" @click="store.reset()">처음부터 다시</button>
    </template>
    <template v-else>
      <EmergencyBanner v-if="store.emergency && store.emergencyNotice" :notice="store.emergencyNotice" />
      <SymptomChat />
      <DepartmentQuickPick v-if="store.chat.length === 0" @pick="pickDepartment" />
      <MedicalDisclaimer />
    </template>
  </main>
</template>

<style>
#app {
  max-width: var(--mp-content-width);
  margin: 0 auto;
  padding: var(--mp-space-4) var(--mp-space-4) var(--mp-space-6);
}
@media (min-width: 768px) {
  #app {
    padding-top: var(--mp-space-6);
  }
}
</style>

<style scoped>
.app-header {
  margin-bottom: var(--mp-space-5);
}
.logo {
  display: flex;
  align-items: center;
  gap: var(--mp-space-2);
  margin: 0;
  font-size: var(--mp-font-xl);
  font-weight: 800;
  letter-spacing: -0.01em;
  color: var(--mp-color-text);
}
.mark {
  width: 28px;
  height: 28px;
  flex: none;
}
.mark rect {
  fill: var(--mp-color-primary);
}
.mark path {
  fill: var(--mp-color-on-primary);
}
.slogan {
  margin: var(--mp-space-1) 0 0;
  font-size: var(--mp-font-sm);
  color: var(--mp-color-text-muted);
}
main {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-4);
}
.restart {
  width: 100%;
}
</style>
