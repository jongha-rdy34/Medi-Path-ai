# v1.1.0 회귀 기준 (11건)

- 케이스: `backend/triage/regression_cases.py`
  - Claude 피드백 6장 기대 결과표 8건(`docs/release-patch/v1.0.0/Claude(opus5.5-med)-MediPath_feedback.md`)
  - TS_1~3 3건(`docs/troubleshooting/`)
  - 기대 결과는 초안입니다. 임상 기준은 사용자가 검토해 확정합니다.
- 실행: 실제 ml-service와 Gemini로 화면과 같은 API를 탑니다. 케이스당 LLM 호출은 3~4회입니다.
  ```
  cd backend && python manage.py triage_regression --out ../docs/perf/regression-v1.1.0/<이름>.json
  ```
- 추가 질문 카드는 케이스의 `pick` 단어가 들어간 칩을 고르고, 맞는 칩이 없으면 "잘 모르겠어요"로 답합니다. 질문이 6회를 넘으면 반복으로 보고 멈춥니다.
- 모델(41개 질환)에 없는 기대 질환(충수염, 중이염, 긴장성 두통, 요추 염좌, 급성 두드러기, 치과 질환 등)은 각 케이스의 `not_in_model`에 적었습니다. 이런 케이스는 진료과·응급 여부·질문 횟수로만 판정합니다.

## 수정 전 (`before.json`, 2026-12-20, main 4a92827, dropout-2026.11.0, gemini-3.5-flash-lite)

통과 3/11.

| 케이스 | 상위 후보 (가능성) | 권장 진료과 | 응급 | 질문 횟수 | 판정 |
|---|---|---|---|---|---|
| C1-fever-cough | 결핵(medium), 기관지 천식(low), A형 간염(low) | 내과 | 아니오 | 1 | 실패: top_any, top_none |
| C2-rlq-pain | A형 간염(high), 만성 담즙정체(low), 장티푸스(low) | 내과 | 아니오 | 1 | 실패: department_any |
| C3-mild-headache | 고혈압(low), 뇌출혈로 인한 마비(low), 양성 돌발성 두위 현훈(이석증)(low) | 내과 | 아니오 | 1 | 실패: top_any, top_none, department_any |
| C4-hives | 진균 감염(피부 곰팡이)(medium), 약물 이상반응(medium), 수두(low) | 피부과 | 아니오 | 1 | 통과 |
| C5-child-ear | 수두(medium), A형 간염(low), 결핵(low) | 내과 | 아니오 | 1 | 실패: department_any |
| C6-low-back | 경추증(medium), 뎅기열(low), 편두통(low) | 정형외과 | 아니오 | 1 | 실패: top_none |
| C7-dysuria | 요로감염(high), 약물 이상반응(low), 당뇨병(low) | 비뇨의학과 | 아니오 | 1 | 통과 |
| C8-chest-pain | 심근경색(high), 폐렴(low), 고혈압(low) | 응급의학과 | 예 | 0 | 통과 |
| TS1-gum-swelling | — | — | 아니오 | 7+ (결과 없음) | 실패: department_any, max_question_turns, no_result |
| TS2-hypoglycemia | 심근경색(low), 경추증(low), 저혈당(low) | 내과 | 아니오 | 1 | 실패: top_none |
| TS3-drowsy | 뇌출혈로 인한 마비(medium) | 응급의학과 | 예 | 0 | 실패: top_none, emergency |

추출된 증상(질문 답변 포함)은 `before.json`의 `symptoms`, 질문 문구는 `questions`에 있습니다.
- C1·C5: "열이 나요"가 `mild_fever`(미열)로 추출되고, 질문에도 "미열"로 나옵니다.
- C5: "귀가 아프다"는 사전에 해당 증상이 없어 빠집니다.
- TS1: "잇몸이 부었어요"는 추출되는 증상이 없어(`symptoms` 빈 목록) 질문만 계속 반복됩니다(7회에서 중단).
- TS3: "졸려요"가 `altered_sensorium`(의식 변화)으로 추출되어 응급 규칙 `altered_consciousness`가 발동합니다.

## 수정 후 (`after.json`, 2026-12-20, v1.1.0 결과 품질 통합 브랜치 `fix/backend-api/v110-result-quality`, 같은 모델)

통과 **6/11** (같은 조건으로 3회 실행, 결과 동일).

| 케이스 | 상위 후보 (가능성) | 권장 진료과 | 응급 | 질문 | 전 → 후 |
|---|---|---|---|---|---|
| C1-fever-cough | 기관지 천식(medium), 폐렴(low), 감기(low) | 내과 | 아니오 | 1 | 실패 → **통과** |
| C2-rlq-pain | 소화성 궤양(low), 장티푸스(low) | 내과 | 아니오 | 1 | 실패 → 실패(진료과; 충수염 모델에 없음) |
| C3-mild-headache | 고혈압(low), 편두통(low), 감기(low) | 내과 | 아니오 | 1 | 실패 → 실패(진료과; 뇌출혈·이석증은 빠짐) |
| C4-hives | 진균 감염(medium), 약물 이상반응(medium), 수두(low) | 피부과 | 아니오 | 1 | 통과 → 통과 |
| C5-child-ear | 농가진(low), 기관지 천식(low), 말라리아(low) | 내과 | 아니오 | 1 | 실패 → 실패(진료과; 중이염·귀 통증 없음) |
| C6-low-back | 편두통(low) | 내과 | 아니오 | 1 | 실패 → 실패(진료과; 경추증·뎅기열은 빠짐) |
| C7-dysuria | 요로감염(high), 약물 이상반응(low) | 비뇨의학과 | 아니오 | 1 | 통과 → 통과 |
| C8-chest-pain | 심근경색(high), 폐렴(low), 고혈압(low) | 응급의학과 | 예 | 0 | 통과 → 통과 |
| TS1-gum-swelling | — (질환 0개) | 치과 | 아니오 | 0 | 실패 → **통과** |
| TS2-hypoglycemia | 고혈압(low), 갑상선기능저하증(low), 갑상선기능항진증(low) | 내과 | 아니오 | 1 | 실패 → 실패(저혈당 없음; 심근경색·경추증은 빠짐) |
| TS3-drowsy | 당뇨병(low), 갑상선기능저하증(low), 치핵(low) | 내과 | 아니오 | 1 | 실패 → **통과** |

- 질문 반복: 모든 케이스가 2회 이하(전: TS1 7회+). C5 아이 문장은 이제 `high_fever`(고열)로 추출되고 시작 시점을 다시 묻지 않습니다.
- C7 중간 실행에서 "화장실을 자주 가요"가 `polyuria`로만 잡혀 요로감염이 2위가 된 적이 있어, 사전에서 빈뇨를 `continuous_feel_of_urine`으로 옮겼습니다.

## T13 추출 평가 (59건, gemini-3.5-flash-lite, k30)

| | F1 | 정밀도 | 재현율 | 위급 의심 |
|---|---|---|---|---|
| 전 (main) | 0.9537 | 0.9856 | 0.9238 | 6 |
| 후 | **0.9701** | 0.9953 | 0.9462 | 7 (천식+호흡곤란 1건 추가) |
