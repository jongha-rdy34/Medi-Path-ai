<script setup lang="ts">
// Home card "내 주변 병원": a small Kakao map at my location and a way into the hospital search.
// No hospital is searched here: /api/hospitals needs a department, which the user picks next.
import { computed, onBeforeUnmount, ref, useTemplateRef, watch } from 'vue'

import { createMiniMap, type MiniMap } from './kakaoMap'
import { useMyLocation } from './myLocation'

defineEmits<{ find: [] }>()

const { state, request } = useMyLocation()
const mapEl = useTemplateRef<HTMLElement>('mapEl')
const mapError = ref('')
let map: MiniMap | null = null
let alive = true

const ready = computed(() => state.status === 'ready' && state.coords !== null)

watch(
  [() => state.coords, mapEl],
  async ([coords, el]) => {
    if (!coords || !el) return
    if (map) return map.setCenter(coords)
    try {
      const made = await createMiniMap(el, coords)
      if (alive) map = made
    } catch (e) {
      console.warn('[NearbyMapCard] map unavailable:', (e as Error).message) // for developers only
      mapError.value = '지도를 불러오지 못했어요. 진료과를 고르면 병원 목록은 볼 수 있어요.'
    }
  },
  { flush: 'post' },
)

onBeforeUnmount(() => {
  alive = false
})
</script>

<template>
  <section class="nearby mp-card" aria-labelledby="nearby-title" data-test="nearby-map-card">
    <div class="head">
      <h2 id="nearby-title">내 주변 병원</h2>
      <span v-if="ready" class="place">{{ state.label }} 기준</span>
    </div>

    <div v-if="ready" class="map-box">
      <div ref="mapEl" class="map" data-test="mini-map" role="img" :aria-label="`${state.label} 주변 지도`" />
      <p v-if="mapError" class="map-error" data-test="mini-map-error">{{ mapError }}</p>
    </div>
    <div v-else class="map-box empty">
      <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        <path d="M12 21s7-6.2 7-12a7 7 0 1 0-14 0c0 5.8 7 12 7 12z" />
        <circle cx="12" cy="9" r="2.5" />
      </svg>
      <p>{{ state.message || '내 위치를 켜면 주변 지도를 보여 드려요.' }}</p>
      <button
        type="button"
        class="mp-button mp-button--secondary"
        data-test="map-locate"
        :disabled="state.status === 'asking'"
        @click="request"
      >
        {{ state.status === 'asking' ? '위치 확인 중…' : '내 위치 켜기' }}
      </button>
    </div>

    <button type="button" class="find" data-test="map-find" @click="$emit('find')">진료과 골라 병원 찾기 →</button>
  </section>
</template>

<style scoped>
.nearby {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-3);
}
.head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--mp-space-2);
}
h2 {
  margin: 0;
  font-size: var(--mp-font-md);
}
.place {
  font-size: var(--mp-font-xs);
  color: var(--mp-color-text-muted);
}
.map-box {
  position: relative;
  flex: 1;
  min-height: 160px;
  border-radius: var(--mp-radius-md);
  overflow: hidden;
  background: var(--mp-color-primary-soft);
}
.map {
  position: absolute;
  inset: 0;
}
.map-error {
  position: absolute;
  inset: auto var(--mp-space-2) var(--mp-space-2);
  margin: 0;
  padding: var(--mp-space-2);
  border-radius: var(--mp-radius-sm);
  background: var(--mp-color-surface);
  font-size: var(--mp-font-xs);
}
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--mp-space-2);
  padding: var(--mp-space-4);
  text-align: center;
}
.empty svg {
  width: 32px;
  height: 32px;
  fill: none;
  stroke: var(--mp-color-primary);
  stroke-width: 1.6;
}
.empty p {
  margin: 0;
  font-size: var(--mp-font-sm);
  color: var(--mp-color-text);
}
.find {
  align-self: flex-start;
  min-height: var(--mp-touch-min);
  padding: 0;
  border: none;
  background: none;
  color: var(--mp-color-primary);
  font-size: var(--mp-font-sm);
  font-weight: 700;
  cursor: pointer;
}
</style>
