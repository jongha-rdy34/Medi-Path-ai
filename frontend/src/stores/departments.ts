// Department quick pick (2026-12-10): a user who already knows the department goes straight to
// the hospital finder, without the LLM or the classifier. Names come from the finder's copy of
// data/mappings/departments.csv (features/hospitals/departments.ts, checked against the CSV).
//
// Shown first: the departments people visit most. 의원 daily patients (HIRA, via Medical Times):
// 이비인후과, 소아청소년과, 정형외과, 내과 lead; 내과 and 피부과 are also the departments this
// service recommends most (data/mappings/disease_department.csv: 내과 30, 피부과 7 diseases).
// Left out: 응급의학과 (emergencies go to 119, not a hospital list), departments with no NMC code
// (the search would ignore the department) and lab or imaging departments nobody visits directly.
import { DEPARTMENTS, type DepartmentOption } from '../features/hospitals/departments'

const COMMON_CODES = ['01', '13', '05', '11', '14', '12', '10', '15', '02', '03']
const EXCLUDED = new Set([
  '24', // 응급의학과: 119
  '00', '20', '25', '26', // no NMC 진료과목 code
  '16', '17', '18', '19', '22', // 영상의학과, 방사선종양학과, 병리과, 진단검사의학과, 핵의학과
])

const byCode = new Map(DEPARTMENTS.map((d) => [d.code, d]))

export const COMMON_DEPARTMENTS: DepartmentOption[] = COMMON_CODES.map((c) => byCode.get(c)!)
export const MORE_DEPARTMENTS: DepartmentOption[] = DEPARTMENTS.filter(
  (d) => !EXCLUDED.has(d.code) && !COMMON_CODES.includes(d.code),
)

export function findDepartment(code: string): DepartmentOption | null {
  return [...COMMON_DEPARTMENTS, ...MORE_DEPARTMENTS].find((d) => d.code === code) ?? null
}
