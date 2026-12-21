// Emergency-room list helpers (T60, design 2026-12-21): the bed box on each card and pin, the two
// sorts (거리순 / 병상순) and the two filters (병상 있는 곳만 / 소아 병상). The API already answers
// nearest first, so 거리순 keeps its order and every sort is stable on it.
import type { BedStatus, EmergencyRoom } from './types'

export type ErSort = 'distance' | 'beds'

/** What the screen shows: the API's bed_status, with 'available' split into 여유 and 혼잡. */
export type BedTone = BedStatus | 'crowded'

export const BED_LABELS: Record<BedTone, string> = {
  available: '병상 여유',
  crowded: '혼잡',
  full: '만석',
  overcrowded: '과밀',
  unknown: '정보 없음',
}

/** Pin and badge colours by tone (the legend under the map uses the same). */
export const BED_COLORS: Record<BedTone, string> = {
  available: '#15803d',
  crowded: '#c2410c',
  full: '#b91c1c',
  overcrowded: '#7f1d1d',
  unknown: '#94a3b8',
}

// 혼잡 (rule C, decided 2026-12-21): free beds are 2 or fewer, or 10% or less of the ER's beds.
// Worked out here from beds.available/total, so the API and contract stay as they are.
const CROWDED_FREE = 2
const CROWDED_SHARE = 0.1

export function bedTone(r: EmergencyRoom): BedTone {
  if (r.bed_status !== 'available') return r.bed_status
  const free = r.beds.available ?? 0
  const total = r.beds.total
  return free <= CROWDED_FREE || (total !== null && total > 0 && free / total <= CROWDED_SHARE)
    ? 'crowded'
    : 'available'
}

/** "7/20" free of total. An overcrowded room (negative free beds, contract 0.8.1) shows 0 free:
 *  the label says 과밀, and a negative count would only confuse. */
export function bedBox(r: EmergencyRoom): { label: string; count: string; tone: BedTone } {
  const free = r.beds.available
  const count =
    free === null ? '–' : r.beds.total === null ? String(Math.max(free, 0)) : `${Math.max(free, 0)}/${r.beds.total}`
  const tone = bedTone(r)
  return { label: BED_LABELS[tone], count, tone }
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
