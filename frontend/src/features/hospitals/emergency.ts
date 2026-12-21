// Emergency-room list helpers (T60, design 2026-12-21): the bed box on each card and pin, the two
// sorts (거리순 / 병상순) and the two filters (병상 있는 곳만 / 소아 병상). The API already answers
// nearest first, so 거리순 keeps its order and every sort is stable on it.
import type { BedStatus, EmergencyRoom } from './types'

export type ErSort = 'distance' | 'beds'

export const BED_LABELS: Record<BedStatus, string> = {
  available: '병상 있음',
  full: '만석',
  overcrowded: '과밀',
  unknown: '정보 없음',
}

/** Pin and badge colours by bed status (the legend under the map uses the same). */
export const BED_COLORS: Record<BedStatus, string> = {
  available: '#15803d',
  full: '#b91c1c',
  overcrowded: '#7f1d1d',
  unknown: '#94a3b8',
}

/** "7/20" free of total. An overcrowded room (negative free beds, contract 0.8.1) shows 0 free:
 *  the label says 과밀, and a negative count would only confuse. */
export function bedBox(r: EmergencyRoom): { label: string; count: string; tone: BedStatus } {
  const free = r.beds.available
  const count =
    free === null ? '–' : r.beds.total === null ? String(Math.max(free, 0)) : `${Math.max(free, 0)}/${r.beds.total}`
  return { label: BED_LABELS[r.bed_status], count, tone: r.bed_status }
}

/** 병상순: most free beds first; overcrowded (negative) after full; no data last. */
export function sortRooms(rooms: EmergencyRoom[], sort: ErSort): EmergencyRoom[] {
  if (sort === 'distance') return rooms
  const free = (r: EmergencyRoom) => r.beds.available ?? -1e9
  return [...rooms].sort((a, b) => free(b) - free(a))
}

export function filterRooms(rooms: EmergencyRoom[], f: { bedsOnly: boolean; pediatric: boolean }): EmergencyRoom[] {
  return rooms.filter(
    (r) => (!f.bedsOnly || r.bed_status === 'available') && (!f.pediatric || (r.beds.pediatric_available ?? 0) > 0),
  )
}
