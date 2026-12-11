# AI Hub 진료과 대조 요약 (41개 질환)

사용자가 Colab에서 `notebooks/aihub_01_download_and_tables.ipynb`를 실행한 결과(2026-12-09)의 **집계만** 옮깁니다. 원문(답변 텍스트)과 전체 질환 대응표(약 500종)는 넣지 않습니다(AI Hub 이용약관 확인 전).

- 일치 표기: `Y` 같음 · `alt` 우리 대안 진료과와 같음 · `N` 다름 · `-` AI Hub에서 질환을 찾지 못함
- 절차와 최종 판단: `data/mappings/REVIEW.md` 0-3절

## 1차 결과 (2026-12-09)

| 일치 | 개수 | 질환 |
|---|---|---|
| Y | 24 | (나머지) |
| alt | 4 | heart_attack, paralysis_brain_hemorrhage(응급, 우리 24), chicken_pox, varicose_veins |
| N | 2 | fungal_infection(우리 피부과, AI Hub 내과 0.70), gerd |
| 매칭 없음 | 11 | allergy, chronic_cholestasis, gastroenteritis, cervical_spondylosis, jaundice, hepatitis_a, hepatitis_d, hepatitis_e, alcoholic_hepatitis, common_cold, hemorrhoids |

표본이 아주 적은 행: gerd 2, peptic_ulcer 2, hepatitis_b 2, hepatitis_c 2, urinary_tract_infection 2. 판단 근거로 약합니다. 다음 실행부터 비교표에 `표본 적음(<20)` 열이 붙습니다.

## 진료과 이름 대응 보완 (2026-12-10, `aihub_department_to_hira.csv`)

1차 실행에서 심평원 코드로 바꾸지 못한 AI Hub 진료과 이름 31개(`unmapped_aihub_departments.csv`, 이름·건수만)를 추가했습니다. 원래 이름은 그대로 두고 `kind` 열로 종류를 구분합니다.

| kind | 이름(건수) → 코드 |
|---|---|
| typo | 소하청소년과(1255)·소아청년과(35) → 11, 냐과(39) → 01, 가정희학과(24) → 23, 비뇨의힉과(1) → 15 |
| variant | 심장내과(1013)·심혈관내과(192)·간담췌내과(56)·내분비대사과(42)·종양혈액과(2) → 01, 정신의학과(840)·신경정신의학과(291)·건강정신의학과(21) → 03, 영상진단의학과(1477)·방사선과(56) → 16, 간담도췌외과(60)·유방내분비외과(20) → 04 |
| variant, review=check | 소아정형외과(601)·소아내분비대사과(406)·소아정신과(337)·소아신경과(19)·신생아과(18) → 11. 성인 기준 서비스라 05·01·03·02가 맞을 수도 있음(사용자 판단) |
| compound | 소화기내과가정의학과(30) → 01, 소아청소년과흉부외과(17) → 11, 소아청소년과감염내과(3) → 11. 첫 진료과로 대응하고, 집계(`build_dept_table.py`)에서는 아는 진료과 이름들로 나눠 셉니다 |
| invalid | 의학유전학과(3692)·의학유전학(163)·유전의학과(12)·의학유전과(6): 심평원 진료과목에 대응 없음. 안경(148): 라벨 오류로 보임(안과 12로 볼지는 review=check). 클라인펠터증후군(34): 질환명이 진료과 칸에 들어간 오류. **학습 라벨과 집계에서 모두 제외** |

## 매칭 없음 11개 보완

질환이 AI Hub에 없다기보다 이름이 다를 가능성이 큽니다(감기/급성 비인두염, 위장관염/장염, 치핵/치질, 경추 척추증/목디스크, 알코올성 간질환, 담즙정체). `compare_kaggle.py`의 별칭 사전(ALIASES)에 한글·영문 이름을 보강했고, 괄호가 있는 AI Hub 이름("치핵(치질)")은 괄호를 뺀 이름으로도 찾습니다.

그래도 남으면 실데이터 질환명에서 후보를 찾는 보조 스크립트를 로컬에서 돌립니다(출력은 질환명·건수만):

```bash
python data/aihub/find_disease_names.py data/aihub/out/aihub_disease_department_counts.csv
```

맞는 이름을 ALIASES에 추가해 달라고 엔지니어링 agent에 전달하면 됩니다(이름 목록만).

## 사용자 최종 판단 (`REVIEW.md` 0-3절, 2026-12-10 확인)

`REVIEW.md` 0-3절에는 GPT 교차 검증 의견표가 붙어 있고, 마지막 칸 "우리 진료과 판단"은 유지 12 · 변경 권장 1(allergy: 이비인후과 → 내과) · 애매 1(chicken_pox)입니다. 하지만 원래 표의 **"최종" 칸은 비어 있고**(체크 안 됨), 감기 행은 중간에서 잘렸으며, heart_attack·varicose_veins 행은 없습니다.
그래서 **`disease_department.csv`는 바꾸지 않았습니다.** 응급 2종(심근경색, 뇌출혈 마비)은 사용자 결정 전까지 24(응급의학과)를 유지합니다.

| 질환 | 현재 | GPT 의견 | 반영 |
|---|---|---|---|
| allergy | 13 이비인후과(대안 01·14·24) | 01 내과, 변경 권장 | 보류: 사용자가 "최종" 칸에 변경을 적으면 반영 |
| chicken_pox | 14 피부과(대안 11·01) | 01 내과, 애매 | 보류 |
| fungal_infection, gerd 등 12개 | 그대로 | 유지 | 변경 없음 |
| heart_attack, paralysis_brain_hemorrhage | 24 | 뇌출혈 유지(심근경색 행 없음) | 24 유지(안전 원칙) |
| varicose_veins | 04(대안 07) | 행 없음 | 변경 없음 |
