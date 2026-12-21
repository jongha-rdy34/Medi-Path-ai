import type { Day, OpeningHours } from './types'

export const DAY_LABELS: Record<Day, string> = {
  mon: '월',
  tue: '화',
  wed: '수',
  thu: '목',
  fri: '금',
  sat: '토',
  sun: '일',
  holiday: '공휴일',
}

export function formatDistance(meters: number): string {
  if (meters < 1000) return `${meters}m`
  const km = meters / 1000
  return Number.isInteger(km) ? `${km}km` : `${km.toFixed(1)}km`
}

export function formatHours(h: OpeningHours): string {
  const close = h.crosses_midnight ? `다음날 ${h.close}` : h.close
  return `${DAY_LABELS[h.day]} ${h.open}~${close}`
}

/** HH:MM in Korea time, whatever offset the server used. */
export function formatTime(iso: string): string {
  return new Intl.DateTimeFormat('ko-KR', {
    timeZone: 'Asia/Seoul',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(new Date(iso))
}

export type BadgeTone = 'open' | 'closed' | 'unknown'

export function openBadge(isOpen: boolean | null): { label: string; tone: BadgeTone } {
  if (isOpen === null) return { label: '시간 정보 없음', tone: 'unknown' }
  return isOpen ? { label: '현재 진료 가능', tone: 'open' } : { label: '진료 종료', tone: 'closed' }
}

const WEEKDAY: Record<string, Day> = { Mon: 'mon', Tue: 'tue', Wed: 'wed', Thu: 'thu', Fri: 'fri', Sat: 'sat', Sun: 'sun' }

/** "오늘 09:00~18:00" for the Korean weekday of `now`, or null when today has no hours listed
 *  (the data may simply be missing that day, so it is not called a day off). */
export function todayHours(hours: OpeningHours[], now: Date = new Date()): string | null {
  const name = new Intl.DateTimeFormat('en-US', { timeZone: 'Asia/Seoul', weekday: 'short' }).format(now)
  const today = hours.find((h) => h.day === WEEKDAY[name])
  if (!today) return null
  return `오늘 ${formatHours(today).slice(DAY_LABELS[today.day].length + 1)}`
}

/** Kakao Map route link to a place: /link/to/이름,위도,경도.
 *  Docs: https://apis.map.kakao.com/web/guide/#routeurl (order confirmed on devtalk.kakao.com/t/url/138644). */
export function directionsUrl(name: string, p: { lat: number; lng: number }): string {
  return `https://map.kakao.com/link/to/${encodeURIComponent(name)},${p.lat},${p.lng}`
}
