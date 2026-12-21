import { readFileSync } from 'node:fs'

import { expect, test, type Page, type Request } from '@playwright/test'
import { parse } from 'yaml'

// The real HospitalFinder (T21, features/hospitals/) asks the browser for a location and calls
// GET /api/hospitals. Kakao and the public data API are not reachable here or in CI, so
// /api/hospitals answers with the contract example and the Kakao map SDK is blocked: the finder
// must still show the list (map error message only). Location: a fixed test point.
const contract = parse(readFileSync(new URL('../../contracts/openapi.yaml', import.meta.url), 'utf8'))
const HOSPITALS = Object.values(
  contract.paths['/api/hospitals'].get.responses['200'].content['application/json'].examples as Record<
    string,
    { value: { items: unknown[] } }
  >,
)[0]!.value

test.use({ geolocation: { latitude: 37.4979, longitude: 127.0276 }, permissions: ['geolocation'] })

async function fakeHospitalSearch(page: Page): Promise<Request[]> {
  const calls: Request[] = []
  await page.route('https://dapi.kakao.com/**', (route) => route.abort())
  await page.route('**/api/hospitals?**', (route) => {
    calls.push(route.request())
    return route.fulfill({ json: HOSPITALS })
  })
  return calls
}

test('demo sentence -> result -> hospital list', async ({ page }) => {
  const hospitalCalls = await fakeHospitalSearch(page)
  await page.goto('/')
  // Main demo sentence (docs/demo/scenarios.md). AI is stubbed, so the result is fixed.
  await page.getByLabel('증상 입력').fill('무릎이랑 고관절이 쑤시고 걸을 때 더 아파요')
  await page.getByRole('button', { name: '보내기' }).click()

  // Three symptoms: the result comes at once, without a follow-up question (as in the real demo).

  // Near-zero runners-up leave the screen (MIN_DISPLAY_PROB, 2026-12-08): one disease remains.
  await expect(page.locator('[data-test="prediction"]')).toHaveCount(1)
  await expect(page.locator('[data-test="likelihood"]')).toHaveCount(1)
  await expect(page.locator('.result')).not.toContainText('편두통')
  await expect(page.locator('.result')).not.toContainText('%')
  await expect(page.locator('[data-test="order-adjusted"]')).toHaveCount(0)
  await expect(page.getByText('권장 진료과')).toBeVisible()
  await expect(page.locator('[data-test="disclaimer"]')).toContainText('의학적 진단이 아니며')
  await expect(page.locator('[data-test="emergency-banner"]')).toHaveCount(0)

  const finder = page.locator('[data-test="hospital-finder"]')
  await expect(finder).toBeVisible()
  await expect(page.locator('[data-test="prediction"]').first()).toContainText('골관절염')
  await expect(page.locator('[data-test="likelihood"]').first()).toHaveText('가능성 높음')
  await expect(finder).toHaveAttribute('data-department', '05')
  // Phone (iPhone SE): the finder is map first; the hospitals are in the sheet inside its box.
  // The dev server's Vue DevTools button sits over the bottom of the screen.
  await page.addStyleTag({ content: '#__vue-devtools-container__{display:none!important}' })
  await finder.locator('[data-test="sheet-list-toggle"]').click()
  await expect(finder.locator('[data-test="sheet-row"]')).toHaveCount(HOSPITALS.items.length)
  // No Kakao SDK: the list still works and the map says it is unavailable.
  await expect(finder.locator('[data-test="map-error"]')).toBeVisible()
  expect(hospitalCalls.length).toBeGreaterThan(0)
  const query = new URL(hospitalCalls[0]!.url()).searchParams
  expect(query.get('department')).toBe('05')
  expect(Number(query.get('lat'))).toBeCloseTo(37.4979)
})

test('follow-up questions: answer per card, send once -> result', async ({ page }) => {
  await fakeHospitalSearch(page)
  const sent: string[] = []
  page.on('request', (req) => {
    if (req.method() === 'POST' && req.url().endsWith('/messages')) sent.push(req.postDataJSON().text)
  })
  await page.goto('/')
  // One symptom (stub AI): the service asks follow-up questions first.
  await page.getByLabel('증상 입력').fill('어제부터 열이 나요')
  await page.getByRole('button', { name: '보내기' }).click()

  const cards = page.locator('[data-test="question"]')
  await expect(cards).toHaveCount(2)
  const when = cards.nth(0)
  const companions = cards.nth(1)
  await expect(when.locator('legend')).toHaveText('증상이 언제부터 시작됐나요?')
  // "잘 모르겠어요" is on every card (2026-12-11).
  await expect(when.getByRole('button')).toHaveText(['오늘', '1~2일 전', '3일 이상', '잘 모르겠어요'])
  await expect(companions.getByRole('button', { name: '잘 모르겠어요' })).toHaveCount(1)
  await expect(companions).toContainText('여러 개 고를 수 있어요')

  // Choices toggle and are not sent on their own.
  await when.getByRole('button', { name: '오늘' }).click()
  await when.getByRole('button', { name: '1~2일 전' }).click()
  await expect(when.getByRole('button', { name: '오늘' })).toHaveAttribute('aria-pressed', 'false')
  await expect(when.getByRole('button', { name: '1~2일 전' })).toHaveAttribute('aria-pressed', 'true')
  await companions.getByRole('button', { name: '잘 모르겠어요' }).click()
  await companions.getByRole('button', { name: '기침' }).click() // clears "잘 모르겠어요"
  await expect(companions.getByRole('button', { name: '잘 모르겠어요' })).toHaveAttribute('aria-pressed', 'false')
  await companions.getByRole('button', { name: '콧물' }).click()
  await expect(companions.getByRole('button', { name: '기침' })).toHaveAttribute('aria-pressed', 'true')
  await expect(companions.getByRole('button', { name: '콧물' })).toHaveAttribute('aria-pressed', 'true')
  expect(sent).toHaveLength(1)

  await page.getByRole('button', { name: '답변 보내기' }).click()

  await expect(page.locator('[data-test="prediction"]').first()).toBeVisible()
  expect(sent).toEqual([
    '어제부터 열이 나요',
    '증상이 언제부터 시작됐나요? → 1~2일 전 / 함께 있는 증상을 모두 골라 주세요. → 기침, 콧물',
  ])
  await expect(page.locator('[data-test="hospital-finder"]')).toBeVisible()
})

test('emergency -> 119 and ER finder, no hospital list', async ({ page }) => {
  const hospitalCalls = await fakeHospitalSearch(page)
  await page.goto('/')
  await page.getByLabel('증상 입력').fill('갑자기 가슴이 아파요')
  await page.getByRole('button', { name: '보내기' }).click()

  const banner = page.locator('[data-test="emergency-banner"]')
  await expect(banner).toBeVisible()
  await expect(banner.locator('a[href="tel:119"]')).toBeVisible()
  await expect(banner.locator('[data-test="egen-link"]')).toHaveAttribute('href', /^https:\/\/www\.e-gen\.or\.kr/)
  // Diseases are a folded reference on an emergency (design 2026-12-21).
  await expect(page.locator('[data-test="prediction"]').first()).toBeHidden()
  await page.getByText('참고: 가능성 있는 질환과 설명 보기').click()
  await expect(page.locator('[data-test="prediction"]').first()).toBeVisible()
  await expect(page.locator('[data-test="likelihood"]').first()).toBeVisible()
  await expect(page.locator('.result')).not.toContainText('%')
  await expect(page.locator('[data-test="hospital-finder"]')).toHaveCount(0)
  expect(hospitalCalls).toHaveLength(0)
})

test('department quick pick -> hospitals at once, no triage call, back to start', async ({ page }) => {
  const hospitalCalls = await fakeHospitalSearch(page)
  const triageCalls: string[] = []
  page.on('request', (req) => {
    if (req.url().includes('/api/triage/')) triageCalls.push(req.url())
  })
  await page.goto('/')

  const pick = page.getByRole('region', { name: '진료과를 이미 알고 있다면' })
  await expect(pick.locator('[data-test="department"]')).toHaveCount(10)
  await pick.getByRole('button', { name: '더 보기' }).click()
  await expect(pick.getByRole('button', { name: '가정의학과' })).toBeVisible()
  await expect(pick.getByRole('button', { name: '응급의학과' })).toHaveCount(0)
  // Common departments are cards (icon, name, typical symptoms): pick by the card's name.
  await pick.locator('[data-test="department"]', { has: page.locator('.name', { hasText: /^안과$/ }) }).click()

  await expect(page.getByRole('heading', { name: '진료과로 병원 찾기' })).toBeVisible()
  await expect(page.locator('[data-test="department-card"] h2')).toHaveText('안과')
  await expect(page.locator('[data-test="department-notice"]')).toContainText('119')
  const finder = page.locator('[data-test="hospital-finder"]')
  await expect(finder).toHaveAttribute('data-department', '12')
  // Phone (iPhone SE): the finder is map first; the hospitals are in the sheet inside its box.
  // The dev server's Vue DevTools button sits over the bottom of the screen.
  await page.addStyleTag({ content: '#__vue-devtools-container__{display:none!important}' })
  await expect(finder.locator('[data-test="sheet"]')).toContainText(`안과 ${HOSPITALS.items.length}곳`)
  await finder.locator('[data-test="sheet-list-toggle"]').click()
  await expect(finder.locator('[data-test="sheet-row"]')).toHaveCount(HOSPITALS.items.length)
  await finder.locator('[data-test="sheet-row"]').first().click()
  await expect(finder.locator('[data-test="sheet-card"] a[data-test="directions"]')).toBeVisible()
  expect(new URL(hospitalCalls[0]!.url()).searchParams.get('department')).toBe('12')
  await expect(page.locator('[data-test="prediction"]')).toHaveCount(0)

  // Browser back returns to the first screen; so does our own back button.
  await page.goBack()
  await expect(page.getByLabel('증상 입력')).toBeVisible()
  await pick.locator('[data-test="department"]', { has: page.locator('.name', { hasText: /^피부과$/ }) }).click()
  await expect(finder).toHaveAttribute('data-department', '14')
  await page.locator('[data-test="back"]').click()
  await expect(page.getByLabel('증상 입력')).toBeVisible()

  // No session, no symptom extraction, no classifier: the backend LLM was never reached.
  expect(triageCalls).toEqual([])
})

test('실시간 응급실 from the first screen -> ER page, back to start', async ({ page }) => {
  const triageCalls: string[] = []
  page.on('request', (req) => {
    if (req.url().includes('/api/triage/')) triageCalls.push(req.url())
  })
  await page.goto('/')

  const pick = page.getByRole('region', { name: '진료과를 이미 알고 있다면' })
  await pick.locator('[data-test="er-entry"]').click()

  await expect(page.getByRole('heading', { name: '실시간 응급실' })).toBeVisible()
  await expect(page.locator('a[href="tel:119"]').filter({ hasText: '119에 전화하기' })).toBeVisible()
  // Here the backend has no collected ER data and cannot reach the public API, so the finder
  // hides itself (503) and the page points to the portal instead of going blank.
  await expect(page.locator('[data-test="er-unavailable"], [data-test="nearby-er"]')).toBeVisible()

  await page.goBack()
  await expect(page.getByLabel('증상 입력')).toBeVisible()
  await pick.locator('[data-test="er-entry"]').click()
  await page.locator('[data-test="back"]').click()
  await expect(page.getByLabel('증상 입력')).toBeVisible()
  expect(triageCalls).toEqual([])
})

// Design 2026-12-21: on a phone the ER card and all 10 departments fit in about 2/3 of the screen.
test('department quick pick: the whole block fits in 2/3 of a 390 x 844 phone', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  const height = await page.evaluate(() => {
    const head = document.getElementById('quick-pick-title')!.getBoundingClientRect()
    const cards = [...document.querySelectorAll('.departments > li')].map((e) => e.getBoundingClientRect())
    return Math.max(...cards.map((r) => r.bottom)) - head.top
  })
  expect(height).toBeLessThanOrEqual((844 * 2) / 3)
})

test('feedback: 2 points -> consent question -> allow, against the real backend (D)', async ({ page }) => {
  await fakeHospitalSearch(page)
  await page.goto('/')
  await page.getByLabel('증상 입력').fill('무릎이랑 고관절이 쑤시고 걸을 때 더 아파요')
  await page.getByRole('button', { name: '보내기' }).click()

  const box = page.locator('[data-test="result-feedback"]')
  await expect(box.getByText('도움이 됐나요?')).toBeVisible()
  await box.getByRole('radio', { name: /^2/ }).click()
  await box.locator('select[data-test="visited"]').selectOption('05')
  await expect(box.locator('textarea')).toHaveAttribute(
    'placeholder',
    '앱 사용 의견을 적어 주세요(증상·개인정보는 적지 마세요)',
  )
  await box.locator('textarea').fill('글씨가 조금 작아요')
  // Five ratings fit on a 320px-wide phone (iPhone SE): nothing sticks out of the page.
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
    page.viewportSize()!.width,
  )
  const feedback = page.waitForResponse((r) => r.url().endsWith('/feedback'))
  await box.getByRole('button', { name: '의견 보내기' }).click()
  expect(await (await feedback).json()).toEqual({ saved: true, ask_consent: true })

  await expect(box).toContainText('입력하신 문장을 서비스 개선에 사용해도 될까요? (개인정보는 자동으로 가려집니다)')
  const consent = page.waitForResponse((r) => r.url().endsWith('/consent'))
  await box.getByRole('button', { name: '허용' }).click()
  expect(await (await consent).json()).toEqual({ saved: true })
  await expect(box.locator('[data-test="feedback-thanks"]')).toBeVisible()
})

// v1.1.0: "정신건강의학과" spilled out of its button on laptop widths (grid min 104px).
// Every department name must fit inside its button's content box, on one line, at each width.
// 2026-12-20: buttons also hold typical symptoms, which may wrap; the name itself may not.
for (const width of [1366, 1280, 360, 320]) {
  test(`department quick pick: names fit their buttons at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/')
    await page.locator('[data-test="more-departments"]').click()
    const buttons = page.locator('[data-test="department"]')
    await expect(buttons.filter({ hasText: '정신건강의학과' })).toHaveCount(1)
    const misfits = await buttons.evaluateAll((els) =>
      els
        .map((e) => {
          const cs = getComputedStyle(e)
          const box = e.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)
          const range = document.createRange()
          range.selectNodeContents(e.querySelector('.name') ?? e)
          const rects = [...range.getClientRects()]
          const text = Math.max(...rects.map((r) => r.width))
          const lines = new Set(rects.map((r) => Math.round(r.top))).size
          return { name: e.querySelector('.name')?.textContent?.trim(), fits: text <= box + 0.5 && lines === 1 }
        })
        .filter((r) => !r.fits)
        .map((r) => r.name),
    )
    expect(misfits).toEqual([])
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  })
}
