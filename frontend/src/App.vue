<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted } from 'vue'

import DepartmentHospitals from './components/DepartmentHospitals.vue'
import DepartmentQuickPick from './components/DepartmentQuickPick.vue'
import EmergencyBanner from './components/EmergencyBanner.vue'
import GuideCard from './components/GuideCard.vue'
import MedicalDisclaimer from './components/MedicalDisclaimer.vue'
import ResultView from './components/ResultView.vue'
import SymptomChat from './components/SymptomChat.vue'
import EmergencyRoomsPage from './features/hospitals/EmergencyRoomsPage.vue'
import LocationChip from './features/hospitals/LocationChip.vue'
import NearbyMapCard from './features/hospitals/NearbyMapCard.vue'
import { useTriageStore } from './stores/triage'

const store = useTriageStore()

// The first screen (nothing typed yet) uses the wide layout; the conversation, the result and the
// department view keep the narrow reading column.
const home = computed(() => store.stage === 'chat' && store.chat.length === 0)
// The department and result views keep the home width, so the page does not narrow between them.
const wide = computed(
  () => home.value || store.stage === 'department' || store.stage === 'result' || store.stage === 'emergency',
)

// "진료과 골라 병원 찾기" on the map card: the hospital search needs a department, so go there.
async function toDepartments() {
  await nextTick()
  const heading = document.getElementById('quick-pick-title')
  heading?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  heading?.focus({ preventScroll: true })
}

// The department view is one browser history entry, so the browser's back button (and ours,
// which calls history.back()) returns to the first screen. There is no router in this app.
function pickDepartment(code: string) {
  store.pickDepartment(code)
  if (store.stage !== 'department') return
  history.pushState({ view: 'department', code }, '')
  window.scrollTo?.(0, 0)
}

// "실시간 응급실" on the first screen: one history entry, like the department view.
function openEmergencyRooms() {
  store.openEmergencyRooms()
  if (store.stage !== 'emergency') return
  history.pushState({ view: 'emergency' }, '')
  window.scrollTo?.(0, 0)
}

// Logo: back to the first screen. The department view is a history entry, so leave it the way
// the back button does; otherwise clear the conversation or result.
function goHome() {
  if (store.stage === 'department' || store.stage === 'emergency') history.back()
  else store.reset()
  window.scrollTo?.(0, 0)
}

function goBack() {
  history.back()
}

function onPopState(event: PopStateEvent) {
  const state = event.state as { view?: string; code?: string } | null
  if (state?.view === 'department' && state.code) store.pickDepartment(state.code)
  else if (state?.view === 'emergency') store.openEmergencyRooms()
  else if (store.stage === 'department') store.leaveDepartment()
  else if (store.stage === 'emergency') store.leaveEmergencyRooms()
}

onMounted(() => window.addEventListener('popstate', onPopState))
onBeforeUnmount(() => window.removeEventListener('popstate', onPopState))
</script>

<template>
  <p class="urgent-strip" role="note" data-test="urgent-strip">
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M12 3 2 20h20L12 3zM12 10v4M12 17h.01" /></svg>
    <span>가슴 통증, 숨이 참, 의식 흐림 등 위급한 증상은 입력하지 말고 즉시 <a href="tel:119">119</a>에 전화하세요.</span>
  </p>
  <header class="app-header">
    <div class="bar">
      <a href="/" class="brand" data-test="home-link" aria-label="MediPath 처음 화면으로" @click.prevent="goHome">
        <!-- Same mark as public/favicon.svg (icon 03: cross + arrow, Medi + Path). -->
        <svg class="mark" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
          <rect width="16" height="16" rx="3.5" />
          <path
            fill-rule="evenodd"
            d="M2.5 6.4 H5 V3.4 Q5 2.8 5.6 2.8 H7.8 Q8.4 2.8 8.4 3.4 V6.4 H11 V5 Q11 4.6 11.4 4.95 L14.25 7.7 Q14.55 8 14.25 8.3 L11.4 11.05 Q11 11.4 11 11 V9.6 H8.4 V12.6 Q8.4 13.2 7.8 13.2 H5.6 Q5 13.2 5 12.6 V9.6 H2.5 Q1.9 9.6 1.9 9 V7 Q1.9 6.4 2.5 6.4 Z"
          />
        </svg>
        <div class="names">
          <h1 class="logo">MediPath</h1>
          <span class="ko" aria-hidden="true">메디패스</span>
        </div>
      </a>
      <LocationChip />
    </div>
  </header>
  <main :class="{ wide }">
    <DepartmentHospitals
      v-if="store.stage === 'department' && store.department"
      :department="store.department"
      @back="goBack"
    />
    <EmergencyRoomsPage v-else-if="store.stage === 'emergency'" @back="goBack" />
    <template v-else-if="store.stage === 'result' && store.result">
      <ResultView :result="store.result" />
      <button type="button" class="mp-button mp-button--secondary restart" @click="store.reset()">처음부터 다시</button>
    </template>
    <template v-else>
      <section v-if="home" class="hero">
        <p class="title"><span>증상에서 진료까지,</span> <span>더 나은 의료 선택의 시작</span></p>
        <p class="sub">어디가 어떻게 불편하신가요? 지금 겪고 있는 증상을 편하게 적어 보세요.</p>
      </section>
      <EmergencyBanner v-if="store.emergency && store.emergencyNotice" :notice="store.emergencyNotice" />
      <div :class="{ 'chat-column': home }">
        <SymptomChat />
      </div>
      <template v-if="home">
        <DepartmentQuickPick @pick="pickDepartment" @emergency="openEmergencyRooms" />
        <div class="cards">
          <NearbyMapCard @find="toDepartments" />
          <GuideCard />
        </div>
      </template>
      <MedicalDisclaimer />
    </template>
  </main>
</template>

<style>
#app {
  min-height: 100vh;
}
</style>

<style scoped>
.urgent-strip {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: var(--mp-space-2);
  margin: 0;
  padding: 10px var(--mp-space-4);
  background: #fef2f2;
  border-bottom: 1px solid #fecaca;
  color: var(--mp-color-danger);
  font-size: var(--mp-font-sm);
  font-weight: 500;
  text-align: center;
}
.urgent-strip svg {
  flex: none;
  width: 16px;
  height: 16px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
}
.urgent-strip a {
  font-weight: 800;
  color: inherit;
}
.app-header {
  border-bottom: 1px solid var(--mp-color-border);
  background: rgb(251 249 244 / 75%);
}
.bar {
  max-width: var(--mp-page-width);
  margin: 0 auto;
  padding: var(--mp-space-3) var(--mp-space-4);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--mp-space-3);
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: var(--mp-touch-min);
  color: inherit;
  text-decoration: none;
}
.mark {
  width: 32px;
  height: 32px;
  flex: none;
}
.mark rect {
  fill: var(--mp-color-primary);
}
.mark path {
  fill: var(--mp-color-on-primary);
}
.names {
  display: flex;
  flex-direction: column;
  line-height: 1.1;
}
.logo {
  margin: 0;
  font-size: 21px;
  font-weight: 800;
  letter-spacing: -0.01em;
  color: var(--mp-color-primary-strong);
}
.ko {
  font-size: 11px;
  color: var(--mp-color-text-muted);
}
main {
  max-width: var(--mp-content-width);
  margin: 0 auto;
  padding: var(--mp-space-5) var(--mp-space-4) var(--mp-space-6);
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-4);
}
main.wide {
  max-width: var(--mp-page-width);
  gap: var(--mp-space-6);
}
.hero {
  margin-top: var(--mp-space-6);
  text-align: center;
}
.hero .title {
  margin: 0;
  font-size: clamp(30px, 5vw, 44px);
  line-height: 1.25;
  font-weight: 800;
  letter-spacing: -0.02em;
  word-break: keep-all;
}
.hero .title span {
  display: block;
}
.hero .sub {
  margin: var(--mp-space-4) 0 0;
  font-size: 17px;
  color: var(--mp-color-text-muted);
  word-break: keep-all;
}
.chat-column {
  width: 100%;
  margin: calc(-1 * var(--mp-space-3)) 0 0;
}
.cards {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--mp-space-3);
}
@media (max-width: 760px) {
  .cards {
    grid-template-columns: minmax(0, 1fr);
  }
}
.restart {
  width: 100%;
}
/* Desktop density (2026-12-20, user: 100% looked like 125%; Chrome at 80% looked right). Real
   sizes instead of CSS zoom, so the Kakao maps keep correct click positions. */
@media (min-width: 1024px) {
  .urgent-strip {
    padding: 6px var(--mp-space-4);
    font-size: var(--mp-font-xs);
  }
  .bar {
    padding: var(--mp-space-1) var(--mp-space-4);
  }
  .mark {
    width: 28px;
    height: 28px;
  }
  .logo {
    font-size: 19px;
  }
  main.wide {
    gap: var(--mp-space-5);
    padding-top: var(--mp-space-4);
  }
  .hero {
    margin-top: var(--mp-space-4);
  }
  .hero .title {
    font-size: 32px;
  }
  .hero .sub {
    margin-top: var(--mp-space-3);
    font-size: var(--mp-font-md);
  }
}
</style>
