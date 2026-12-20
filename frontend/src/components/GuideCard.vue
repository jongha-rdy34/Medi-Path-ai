<script setup lang="ts">
// Home card "이렇게 안내해요": the three steps and what happens to the user's text.
// Wording follows SPEC 6 and AGENTS.md 4 (no full text stored by default, masking, 119 first).
const STEPS = [
  { title: '증상 입력', desc: '평소 말투 그대로' },
  { title: '진료과 안내', desc: '가능성 있는 질환 Top-3' },
  { title: '병원 찾기', desc: '주변 병원·응급실' },
]
</script>

<template>
  <section class="guide mp-card" aria-labelledby="guide-title" data-test="guide-card">
    <h2 id="guide-title">이렇게 안내해요</h2>
    <ol class="steps">
      <li v-for="(s, i) in STEPS" :key="s.title">
        <span class="num" aria-hidden="true">{{ i + 1 }}</span>
        <span class="title">{{ s.title }}</span>
        <span class="desc">{{ s.desc }}</span>
      </li>
    </ol>
    <ul class="facts">
      <li>
        <span class="icon ai" aria-hidden="true">
          <svg viewBox="0 0 24 24"><path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z" /></svg>
        </span>
        <span>
          <strong>Gemini AI 증상 분석</strong>
          <span>문장에서 증상을 골라 가능성 있는 질환과 권장 진료과를 알려 드려요.</span>
        </span>
      </li>
      <li>
        <span class="icon privacy" aria-hidden="true">
          <svg viewBox="0 0 24 24"><path d="M12 3 5 6v5c0 4.5 3 8 7 10 4-2 7-5.5 7-10V6l-7-3zM9 12l2 2 4-4" /></svg>
        </span>
        <span>
          <strong>개인정보 보호</strong>
          <span>입력한 문장은 기본적으로 저장하지 않고, 연락처·주소 같은 정보는 가린 뒤 다뤄요.</span>
        </span>
      </li>
      <li>
        <span class="icon urgent" aria-hidden="true">
          <svg viewBox="0 0 24 24"><path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2" /></svg>
        </span>
        <span>
          <strong>위급 신호는 먼저 119</strong>
          <span>위급해 보이는 증상이면 분석보다 119와 가까운 응급실 안내를 먼저 보여 드려요.</span>
        </span>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.guide {
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-4);
}
h2 {
  margin: 0;
  font-size: var(--mp-font-md);
}
.steps {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--mp-space-2);
  text-align: center;
}
.steps li {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}
.num {
  width: 36px;
  height: 36px;
  border-radius: var(--mp-radius-pill);
  background: var(--mp-color-primary-soft);
  color: var(--mp-color-primary-strong);
  font-weight: 800;
  display: flex;
  align-items: center;
  justify-content: center;
}
.title {
  font-size: var(--mp-font-sm);
  font-weight: 700;
}
.desc {
  font-size: 12px;
  color: var(--mp-color-text-muted);
}
.facts {
  list-style: none;
  margin: 0;
  padding: var(--mp-space-4) 0 0;
  border-top: 1px solid var(--mp-color-border);
  display: flex;
  flex-direction: column;
  gap: var(--mp-space-3);
}
.facts li {
  display: flex;
  gap: var(--mp-space-3);
  align-items: flex-start;
  font-size: var(--mp-font-xs);
  line-height: 1.5;
  color: var(--mp-color-text-muted);
}
.facts strong {
  display: block;
  font-size: var(--mp-font-sm);
  color: var(--mp-color-text);
}
.icon {
  flex: none;
  width: 36px;
  height: 36px;
  border-radius: var(--mp-radius-md);
  display: flex;
  align-items: center;
  justify-content: center;
}
.icon svg {
  width: 18px;
  height: 18px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.ai {
  background: var(--mp-color-primary-soft);
  color: var(--mp-color-primary-strong);
}
.privacy {
  background: #ecfdf5;
  color: #047857;
}
.urgent {
  background: #fef2f2;
  color: var(--mp-color-danger);
}
</style>
