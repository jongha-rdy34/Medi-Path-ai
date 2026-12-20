import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
// Noto Sans KR, served from our own build (no request to Google). Each weight file splits the
// glyphs by unicode-range, so a browser downloads only the parts of the font a page uses.
// https://fontsource.org/fonts/noto-sans-kr/install (OFL-1.1)
import '@fontsource/noto-sans-kr/400.css'
import '@fontsource/noto-sans-kr/500.css'
import '@fontsource/noto-sans-kr/600.css'
import '@fontsource/noto-sans-kr/700.css'
import '@fontsource/noto-sans-kr/800.css'
import './styles/tokens.css'
import './styles/base.css'

// The real API is the default (T30). VITE_USE_MOCK=true serves the contract examples with MSW
// in development, e.g. to work on screens without the backend.
async function enableMocking() {
  if (!import.meta.env.DEV || import.meta.env.VITE_USE_MOCK !== 'true') return
  const { worker } = await import('./mocks/browser')
  await worker.start({ onUnhandledFrame: 'bypass' })
}

enableMocking().then(() => {
  createApp(App).use(createPinia()).mount('#app')
})
