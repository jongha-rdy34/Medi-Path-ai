## 3. Drowsy: "졸려요"가 의식 변화(응급)로 판정됨

- 날짜 / 발견한 곳: 2026-12-20 / 운영 사이트
- 영역: ml-service · LLM (증상 추출)
- 심각도: 보통(일부 기능). 응급이 아닌 사용자를 119로 안내했습니다.
- 관련: PR(TS_3 브랜치 `fix/llm-assistant/TS3-drowsy-not-emergency`), 회귀 케이스 `TS3-drowsy`(`backend/triage/regression_cases.py`)

### 증상
- "어제부터 너무 졸려요"를 입력하면 질문 없이 바로 응급 결과(119 안내, 응급의학과)가 나왔습니다.
- 질환 후보에는 "뇌출혈로 인한 마비"가 나왔습니다.
- 재현: 회귀 러너 `python manage.py triage_regression --only TS3-drowsy`
  - 수정 전 결과: `emergency=True`, 추출 증상 `['altered_sensorium']`(`docs/perf/regression-v1.1.0/before.json`)

### 원인
1. **증상 추출(LLM)이 "졸려요"를 `altered_sensorium`(의식 변화)으로 골랐습니다(확인).**
   - 증상 사전에서 졸림에 가까운 `lethargy`(무기력)의 동의어는 "축 처짐"뿐이었습니다(`data/mappings/symptoms.csv:23`).
   - 추출 프롬프트에는 "의식 저하는 위급"이라는 규칙만 있었고, 졸림과 의식 저하를 구별하는 기준이 없었습니다(수정 전 `ml-service/llm/gemini.py:69`).
2. **응급 규칙이 그대로 발동했습니다(의도된 동작).**
   - `ml-service/safety/red_flags.yaml:22`의 `altered_consciousness`는 `altered_sensorium` 하나로 발동합니다.
   - 규칙 자체는 맞습니다. 잘못된 것은 입력 증상(1번)입니다.
3. 뇌출혈 후보: 모델이 `altered_sensorium` 하나만 받으면 학습 데이터상 "뇌출혈로 인한 마비"가 1순위가 됩니다.

### 해결
- **추출 프롬프트**(`ml-service/llm/gemini.py:75`)
  - 단순 졸림·피곤함은 `lethargy`(또는 `fatigue`)로 고르고, 그것만으로 응급 의심을 켜지 않게 했습니다.
  - "깨워도 반응 없음 / 정신이 혼미 / 횡설수설"은 `altered_sensorium`이라고 적었습니다.
- **규칙 기반 안전장치**(`ml-service/llm/provider.py:133` `_is_plain_drowsiness`). LLM이 그래도 `altered_sensorium`·`coma`를 고를 때를 대비합니다.
  - 근거 조각에 졸림·피곤 표현만 있으면 `lethargy`로 바꿉니다.
  - 근거 조각에 "깨워 / 반응 / 의식 / 정신 / 혼미 / 횡설 / 못 알아 / 못 일어나 / 대답 / 쓰러 / 기절" 중 하나라도 있으면 **그대로 둡니다**(애매하면 응급 쪽).
- **증상 사전**: `lethargy` 동의어에 "졸림, 자꾸 졸림, 잠이 쏟아짐"을 더했습니다(`data/mappings/symptoms.csv:23`).
- **응급 규칙(`red_flags.yaml`)은 바꾸지 않았습니다.** `altered_sensorium`·`coma`는 계속 단독으로 응급입니다.
- 고르지 않은 방법: 응급 규칙에서 `altered_sensorium`을 빼거나 다른 증상과 함께 있을 때만 발동하게 하는 것. 실제 의식 저하를 놓칠 수 있어 고르지 않았습니다.

### 응급 감지가 약해졌는지
- 약해진 경로는 하나입니다: **근거 조각이 졸림·피곤 표현뿐이고 위 강한 표현이 하나도 없을 때** `altered_sensorium`을 `lethargy`로 바꿉니다.
  - 예: 보호자가 "아이가 계속 졸려해요"라고만 쓰면 응급으로 판정되지 않습니다(전에는 응급).
  - 소아의 처짐·기면은 위험 신호일 수 있어 발표 "한계"에 적을 항목입니다.
- 같은 문장에 "불러도 대답을 안 해요"가 있으면 응급이 유지됩니다(아래 실측).
- LLM 응급 판정(`emergency_suspected`)은 규칙과 OR로 묶인 그대로입니다.

### 전후 수치
| 지표 | 전 | 후 | 조건 |
|---|---|---|---|
| "어제부터 너무 졸려요" 응급 판정 | 응급 (1/1) | 비응급 (2/2, `lethargy`) | 실제 Gemini(gemini-3.5-flash-lite), 로컬 ml-service |
| "요즘 계속 피곤하고 잠이 쏟아져요" | — | 비응급 (`fatigue`, `lethargy`) | 같음 |
| 의식 저하 표현 3문장 응급 판정 | — | 응급 3/3 (`altered_sensorium` + LLM 응급 의심) | "깨워도 반응이 없어요", "정신이 혼미하고 횡설수설해요", "졸려하더니 불러도 대답을 안 해요" |
| 위급 규칙 회귀(`safety/cases.yaml`) | 통과 | 통과(케이스 3개 추가: 졸림 단독·피로+졸림 비응급, 의식 변화 단독 응급) | `pytest tests/` |
| T13 추출 F1 (59건) | 0.9537 | 0.9701 (P 0.9953, R 0.9462; 위급 의심 6→7, 늘어난 1건은 천식+호흡곤란) | `python -m llm.eval --provider gemini` (k30) |

- 근거: `curl localhost:8001/llm/extract`로 문장마다 1~2회 호출(2026-12-20), `pytest tests/test_drowsy_not_altered.py`

### 재발 방지
- `ml-service/tests/test_drowsy_not_altered.py` (15개)
  - 비응급 쪽: 졸림 표현 5개가 `lethargy`로 바뀌고 응급이 아님
  - 응급 쪽: 의식 저하 표현 6개는 그대로이고 응급 규칙이 발동
  - 중복 방지, 사전 동의어, 프롬프트 문구, Gemini 경로 전체
- `ml-service/safety/cases.yaml`: 위급 규칙 회귀에 케이스 3개 추가
- 회귀 케이스 `TS3-drowsy`(기대: 비응급, 뇌출혈 없음)
