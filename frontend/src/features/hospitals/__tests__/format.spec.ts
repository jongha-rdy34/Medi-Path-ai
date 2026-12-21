import { describe, expect, it } from 'vitest'

import { directionsUrl, formatDistance, formatHours, formatTime, openBadge, todayHours } from '../format'

describe('format', () => {
  it('formats distance in m below 1 km and km above', () => {
    expect(formatDistance(216)).toBe('216m')
    expect(formatDistance(999)).toBe('999m')
    expect(formatDistance(1453)).toBe('1.5km')
    expect(formatDistance(3000)).toBe('3km')
  })

  it('formats one day of hours, marking past-midnight closing', () => {
    expect(formatHours({ day: 'mon', open: '09:30', close: '18:30', crosses_midnight: false })).toBe(
      '월 09:30~18:30',
    )
    expect(formatHours({ day: 'fri', open: '19:00', close: '02:00', crosses_midnight: true })).toBe(
      '금 19:00~다음날 02:00',
    )
    expect(formatHours({ day: 'holiday', open: '13:00', close: '18:00', crosses_midnight: false })).toBe(
      '공휴일 13:00~18:00',
    )
  })

  it('shows evaluated_at as Korea time HH:MM', () => {
    expect(formatTime('2026-11-13T12:00:10+09:00')).toBe('12:00')
    expect(formatTime('2026-11-13T03:05:00Z')).toBe('12:05')
  })

  it('labels open state, unknown when hours are missing', () => {
    expect(openBadge(true)).toEqual({ label: '현재 진료 가능', tone: 'open' })
    expect(openBadge(false)).toEqual({ label: '진료 종료', tone: 'closed' })
    expect(openBadge(null)).toEqual({ label: '시간 정보 없음', tone: 'unknown' })
  })
})

describe('todayHours', () => {
  const hours = [
    { day: 'mon' as const, open: '09:30', close: '18:30', crosses_midnight: false },
    { day: 'fri' as const, open: '19:00', close: '02:00', crosses_midnight: true },
  ]
  it('picks the Korean weekday of the given moment', () => {
    // 2026-12-21 is a Monday; 23:30 UTC on Sunday is already Monday in Seoul.
    expect(todayHours(hours, new Date('2026-12-20T23:30:00Z'))).toBe('오늘 09:30~18:30')
    expect(todayHours(hours, new Date('2026-12-25T03:00:00Z'))).toBe('오늘 19:00~다음날 02:00')
  })
  it('says nothing when today is not listed (missing data is not a day off)', () => {
    expect(todayHours(hours, new Date('2026-12-22T03:00:00Z'))).toBeNull()
    expect(todayHours([], new Date('2026-12-22T03:00:00Z'))).toBeNull()
  })
})

describe('directionsUrl', () => {
  it('builds the Kakao Map route link: name, latitude, longitude', () => {
    expect(directionsUrl('케이 내과', { lat: 37.4995, lng: 127.0263 })).toBe(
      `https://map.kakao.com/link/to/${encodeURIComponent('케이 내과')},37.4995,127.0263`,
    )
  })
})
