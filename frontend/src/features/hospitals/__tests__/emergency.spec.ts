import { describe, expect, it } from 'vitest'

import { bedBox, bedTone, filterRooms, sortRooms } from '../emergency'
import type { EmergencyRoom } from '../types'

function room(id: string, available: number | null, over: Partial<EmergencyRoom> = {}): EmergencyRoom {
  const status = available === null ? 'unknown' : available > 0 ? 'available' : available === 0 ? 'full' : 'overcrowded'
  return {
    emergency_room_id: id,
    name: id,
    level: null,
    address: '',
    phone: null,
    er_phone: null,
    location: { lat: 37.5, lng: 127 },
    distance_m: 0,
    bed_status: status,
    beds: { available, total: available === null ? null : 20, pediatric_available: null },
    equipment: { ct: null, mri: null, angiography: null, ventilator: null },
    ambulance: null,
    updated_at: null,
    ...over,
  }
}

describe('emergency helpers', () => {
  it('labels beds by status with the count, never a negative number', () => {
    expect(bedBox(room('a', 7))).toEqual({ label: '병상 여유', count: '7/20', tone: 'available' })
    expect(bedBox(room('b', 0))).toEqual({ label: '만석', count: '0/20', tone: 'full' })
    expect(bedBox(room('c', -39))).toEqual({ label: '과밀', count: '0/20', tone: 'overcrowded' })
    expect(bedBox(room('d', null))).toEqual({ label: '정보 없음', count: '–', tone: 'unknown' })
    expect(bedBox(room('e', 3, { beds: { available: 3, total: null, pediatric_available: null } })).count).toBe('3')
  })

  it('calls a room crowded (혼잡) when 2 or fewer beds are free, or 10% or less of its beds (rule C, 2026-12-21)', () => {
    const total = (available: number, t: number | null) =>
      room('x', available, { beds: { available, total: t, pediatric_available: null } })
    expect(bedTone(total(1, 50))).toBe('crowded') // count
    expect(bedTone(total(2, 50))).toBe('crowded') // count
    expect(bedTone(total(5, 50))).toBe('crowded') // 10%
    expect(bedTone(total(6, 50))).toBe('available')
    expect(bedTone(total(3, null))).toBe('available') // no total: count only
    expect(bedTone(total(2, null))).toBe('crowded')
    expect(bedTone(total(0, 20))).toBe('full')
    expect(bedTone(total(-3, 20))).toBe('overcrowded')
    expect(bedBox(total(1, 12))).toEqual({ label: '혼잡', count: '1/12', tone: 'crowded' })
  })

  it('keeps the API distance order for 거리순', () => {
    const list = [room('near', 1), room('mid', 9), room('far', null)]
    expect(sortRooms(list, 'distance').map((r) => r.name)).toEqual(['near', 'mid', 'far'])
  })

  it('puts the most free beds first for 병상순, ties by distance, unknown last', () => {
    const list = [room('n1', 2), room('none', null), room('n2', 9), room('crowded', -5), room('n3', 2), room('full', 0)]
    expect(sortRooms(list, 'beds').map((r) => r.name)).toEqual(['n2', 'n1', 'n3', 'full', 'crowded', 'none'])
  })

  it('filters to rooms with free beds and to rooms with free pediatric beds', () => {
    const kid = room('kid', 1, { beds: { available: 1, total: 5, pediatric_available: 2 } })
    const list = [room('free', 3), room('full', 0), room('none', null), kid]
    expect(filterRooms(list, { bedsOnly: true, pediatric: false }).map((r) => r.name)).toEqual(['free', 'kid'])
    expect(filterRooms(list, { bedsOnly: false, pediatric: true }).map((r) => r.name)).toEqual(['kid'])
  })
})
