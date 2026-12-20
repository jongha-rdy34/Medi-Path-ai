# Task List

> 형식: agent-skills `planning-and-task-breakdown`. 에이전트에게 "T21 구현해줘"처럼 번호로 지시하세요.
> 담당: **A** = 서비스 트랙(백엔드, 프론트, 검색, 배포) · **B** = 데이터·AI 트랙(데이터, 모델, LLM)
> 크기: S(1~2파일) · M(3~5파일). L 이상이면 더 쪼갭니다.

---

## Phase 0 — 기반 (W1: 11/11–11/17)

### T00 [A] 저장소와 협업 규칙 · S
GitHub 비공개 저장소를 만들고 SPEC.md와 tasks/를 올립니다. SPEC 7절의 폴더 뼈대를 만들고, AI 에이전트용 규칙 파일을 작성합니다.
- [ ] 저장소 생성, B를 collaborator로 초대, `main` 브랜치 보호(PR + 리뷰 1명 필수) · _사람 작업 대기: 절차는 `docs/github-setup.md`. Free 플랜 비공개 저장소는 브랜치 보호 불가(0단계)_
- [x] 폴더 뼈대, `.gitignore`, `.env.example`, `CODEOWNERS`, `.github/pull_request_template.md`
- [x] `AGENTS.md`(+ `CLAUDE.md`에서 참조): 모듈 경계, 브랜치·커밋 규칙, "자기 모듈 폴더만 수정", "원문 증상 저장 금지"
- [ ] 두 사람 모두 Claude Code에 agent-skills 플러그인을 설치하고, 저장소 `.claude/settings.json`에 플러그인을 등록 · _등록 완료, 각자 설치는 사람 작업(`docs/github-setup.md` 6단계)_
- **검증**: B가 clone한 뒤 테스트 PR을 올리고, 리뷰 없이는 머지가 막히는지 확인
- **의존**: 없음

### T01 [A 작성 / B 리뷰] API 계약 v0 · M
`contracts/openapi.yaml`에 MVP 엔드포인트를 정의합니다.
- `POST /api/triage/sessions` → 세션 생성
- `POST /api/triage/sessions/{id}/messages` → 증상 메시지 전송. 응답은 `추가 질문` 또는 `결과 준비됨`
- `GET /api/triage/sessions/{id}/result` → 질환 Top-3(확률), 권장 진료과, 설명, `emergency` 플래그
- `GET /api/hospitals?lat=&lng=&department=&radius=` → 주변 병원 목록
- 내부 계약 `ml-service POST /predict`: 입력은 구조화 증상, 출력은 질환·확률
- [x] 각 응답의 예시(example)를 포함합니다. Mock 서버가 이 예시를 그대로 씁니다.
- [ ] B가 `/predict` 입출력과 구조화 증상 스키마를 리뷰하고 승인 · _사람 작업 대기: `contracts/ml-service.openapi.yaml`, `openapi.yaml#/components/schemas/StructuredSymptoms`_
- **검증**: `npx @redocly/cli lint contracts/openapi.yaml` 통과
- **의존**: T00

### T02 [A] docker compose와 CI 뼈대 · M
- [x] `infra/docker-compose.yml`: `core` 프로필(frontend, backend, ml-service, postgres), `pipeline` 프로필은 자리만 확보(Elasticsearch는 2026-11-11에 `pipeline`으로 이동)
- [x] 각 서비스 Hello 수준 실행(Django health, FastAPI health, Vite 기본 페이지)
- [x] GitHub Actions: 바뀐 경로별로 lint와 테스트 실행(backend, ml-service: pytest / frontend: vitest·eslint) · _원격 저장소가 생기면 첫 실행 확인 필요_
- **검증**: `docker compose -f infra/docker-compose.yml --profile core up`을 실행하면 세 health 엔드포인트가 모두 200을 반환
- **의존**: T00

### T03 [A] 공공 API 활용신청 · S (범위 축소, 2026-11-11)
Kakao 키 발급은 팀원이 이미 했습니다(설정 절차만 문서화). 공공데이터포털 API 3개를 다룹니다.
- [x] `docs/api-keys.md`: 공공데이터포털에서 건강보험심사평가원 병원정보서비스, 국립중앙의료원 응급의료기관 정보 조회 서비스 활용신청 절차
- [x] **국립중앙의료원 전국 병·의원 찾기 서비스**(T21 MVP용) 신청 절차와 확인 스크립트 추가 (2026-11-11)
- [x] Kakao 앱 설정 절차(카카오맵 사용 설정, Web 플랫폼 도메인) 문서화
- [x] 키를 받은 뒤 바로 실행할 curl 확인 스크립트 · _`infra/scripts/check-public-apis.sh`. 요청 주소는 미검증_
- [x] 키는 `.env`에만 보관하고, 키 이름은 `.env.example`에 기록
- [ ] 활용신청과 키 발급 · _사람 작업 대기_
- **검증**: 키 발급 후 스크립트로 각 API를 1회 호출해 응답을 확인(사람이 실행)
- **의존**: 없음

### T10 [B] 학습 데이터 확보 · S (첫날 신청)
- [x] AI Hub 의료·헬스케어 데이터를 신청합니다. 어떤 데이터셋인지, 이용 조건과 필드는 무엇인지 `data/README.md`에 기록합니다. · _후보·필요 필드·안심존 확인 항목 정리 완료(`data/README.md` 3절). 신청은 사람 작업 대기_ · _확보(2026-12-09): 「초거대 AI 헬스케어 질의응답 데이터」 답변 Validation. 진료과 매핑 검증(`docs/perf/aihub-mapping-check.md`)과 T50에 사용, 원본은 커밋하지 않음_
- [x] Kaggle Disease Symptom 계열 데이터를 내려받습니다(대체안). · _라이선스는 사람이 Kaggle 페이지에서 확인 필요_
- [x] 원본 데이터는 git에 올리지 않습니다(`data/raw/`는 gitignore). 받는 스크립트만 커밋합니다.
- **검증**: `python data/scripts/download.py` 실행 후 `data/raw/`에 파일 생성
- **의존**: 없음

### T11 [B] 질환→진료과 매핑, 증상 사전 · M
- [x] `data/mappings/disease_department.csv`: 질환, 진료과, 근거(출처 URL) · _초안(draft). 출처 URL과 팀 검수는 사람 작업 대기(`data/README.md` 4절)_
- [x] `data/mappings/symptoms.csv`: 표준 증상 ID, 한국어명, 동의어(LLM 구조화 결과가 이 ID를 씁니다)
- [x] 진료과 코드는 심평원 진료과목 코드와 맞춥니다(T21과 연결). · _`data/mappings/departments.csv`_
- **검증**: 매핑 누락 체크 스크립트 실행 시 학습 데이터의 모든 질환이 진료과를 가짐
- **의존**: T10

### ✅ Checkpoint 1 (11/17)
- [ ] 저장소, 브랜치 보호, AGENTS.md 적용 · _저장소·AGENTS.md는 완료. `main` 룰셋이 아직 꺼져 있음(2026-11-11 직접 push가 거부되지 않음)_
- [x] OpenAPI v0 머지
- [x] `compose --profile core up` 정상 동작
- [ ] 데이터와 API 키 확보(또는 대체안 확정) · _Kaggle 대체 데이터와 Gemini 키는 확보. AI Hub 신청·공공데이터포털 키 발급이 남음_

---

## Phase 1 — 병렬 MVP 개발 (W2: 11/18–11/24)

### T20 [A] 프론트: 증상 대화, 결과 화면(Mock) · M
- [x] Vue 3 + Vite + TS + Pinia, MSW로 OpenAPI 예시 응답을 사용 · _예시는 계약에서 추출(`npm run mocks:sync`), 어긋나면 테스트 실패_
- [x] 화면: 증상 입력·대화 → 결과(질환 Top-3 확률 막대, 진료과, 설명) → 병원 목록 · _병원 목록 자리는 `<HospitalFinder :department>`와 같은 props의 임시 컴포넌트. 이후 T30에서 확률 막대 → 단계 라벨, T21 PR 4(#22)에서 진짜 HospitalFinder로 교체하고 임시 컴포넌트 삭제(2026-11-16)_
- [x] `emergency=true`이면 다른 내용보다 위에 119 안내 배너 표시
- [x] 모든 결과 화면 하단에 의료 고지 문구 표시
- **검증**: `npm run test`, 모바일 폭(375px)에서 수동 확인
- **의존**: T01

### T21 [A] 공공데이터(NMC) 병원 검색 + 카카오맵 · M (팀원 담당, 2026-11-11 확정)
**담당: @ley-21** (hospital-search agent). 트래킹: GitHub Issue #1. 전용 폴더와 연결 지점은 `AGENTS.md` 2절. 엔지니어링 agent는 구현하지 않고, 리뷰와 연동만 합니다.
결정(SPEC 결정 표): 병원 데이터는 국립중앙의료원 전국 병·의원 찾기 서비스, Kakao는 지도 SDK와 좌표 → 시도·시군구 변환에만 사용.

PR 4개를 이 순서로 올립니다.
1. **[완료]** 프로토타입과 `nmc_department_codes.csv`(`nmc_code,name_ko`) 업로드 → `prototypes/kakao-hospital-search/` (키 제외) · _PR #2 등_
2. **[완료, #10]** 계약 → `contracts/openapi.yaml`의 `Hospital`·`HospitalSearchResponse`·`/api/hospitals`를 NMC 기준으로 변경. 공동 소유라 상대 리뷰 필수
3. **[완료, #13]** Django 이식 → `backend/hospitals/` 앱과 `GET /api/hospitals`(연결 지점: `INSTALLED_APPS`, `urls.py` 각 한 줄), NMC 응답 fixture 테스트
4. **[완료, #22]** HospitalFinder → `frontend/src/features/hospitals/`의 `<HospitalFinder :department="..." />`(위치 권한, 위치 실패 시 지도 클릭, API 호출, 목록·카카오맵)

- [x] 진료과 필터: 권장 진료과(심평원 코드)가 초기값, 사용자가 변경 가능. 심평원 → NMC 코드 변환은 `backend/hospitals/` 안에서만
- [x] 지금 진료 중(KST, 자정 넘김·전날 심야 연장 포함), 야간 진료(평일 20시 이후), 주말 진료 필터. 전문의 필터·표기 없음
- [x] 공공데이터는 시도+시군구+진료과 단위 6시간 캐시. Kakao 결과는 저장·캐시 금지, 좌표는 캐시 키에 넣지 않음
- [x] 키: `DATA_GO_KR_SERVICE_KEY`, `KAKAO_REST_API_KEY`는 서버 전용. `VITE_KAKAO_MAP_JS_KEY`만 프론트(도메인 등록으로 보호)
- [x] PR 3 수락 기준에 포함: **Kakao 지역 변환 결과의 시군구 표기와 NMC `Q1` 표기가 맞는지 fixture로 확인**(두 단어 시군구, 예: 수원시 장안구) · _실연동 확인: 시 단위로 조회_
- [x] 진료과 이름 규칙(#16): 병원 이름에 진료과(동의어 포함)가 있는 곳만, 종합병원은 예외. **내과(01) 검색에 "가정의학과" 의원 포함**(완료, #21) · _SPEC 4.2절, 사용자 승인 2026-11-13_
- [x] 반경 안의 모든 시군구 검색(#17): 중심점 + 원 위 8개 점 → 반경 안의 시군구를 구해 조회 · _SPEC 4.2절_
- 실연동 결과(2026-11-13): 두 단어 시군구는 시 단위로 조회(기존 한계 해소), 새 도명(강원특별자치도 등)만 동작, 강남역 좌표는 서초구. 첫 조회 0.4 s, 캐시 적중 0.1 s
- 쿼터 메모: 검색 1회에 Kakao 지역 변환 최대 9번 호출 → Kakao 일일 쿼터 계산 기준
- 알려진 한계(SPEC 4.1절): 반경에 살짝 걸친 구 누락(원 위 점 사이), 공휴일 미처리, 신고 기준 진료시간, 새 도명만 동작, 역 이름과 시군구 불일치
- **검증**: 서울 특정 좌표에서 "내과"로 검색 시 결과가 거리순으로 나오고, 세 필터가 fixture 기준 기대 건수와 일치. 캐시 적중·미적중 지연을 측정해 기록
- **의존**: T01, T02, T03(NMC 병·의원 API 키)

### T22 [A] 백엔드: 세션·오케스트레이션(stub) · M
- [x] Django + DRF로 T01의 엔드포인트 구현. ml-service와 LLM은 stub 클라이언트로 대체 · _세션·메시지·결과. `/api/hospitals`는 T21(@ley-21) 담당이라 제외_
- [x] 저장 정책: 원문 증상은 저장하지 않고, 구조화 증상과 시군구만 저장 · _DB·로그에 원문이 없는지 테스트_
- [x] OpenAPI 계약 테스트(schemathesis 또는 스키마 검증) · _jsonschema로 `contracts/openapi.yaml` 스키마 검증_
- [x] 민감 질환 숨김(2026-11-11 사용자 결정): `data/mappings/sensitive_diseases.csv`의 질환은 화면 Top-3·설명에서 빼고 다음 순위로 채움. 진료과 점수에는 포함 · _목록 확정은 사람(REVIEW.md 0절)_
- **검증**: `cd backend && pytest` 통과
- **의존**: T01, T02

### T12 [B] EDA 노트북 · S
- [x] 클래스 불균형, 증상 빈도, 증상 동시출현 히트맵, 진료과 분포 → `data/notebooks/eda.ipynb`
- [x] 중복 행과 고유 증상 조합 수(304개), `Testing.csv`가 `Training.csv`와 겹치는 정도(42행 중 41행)를 노트북에 보여 줍니다. 평가 방식 변경의 근거입니다
- [x] 발표용 핵심 그래프 3~5개를 `docs/figures/`에 저장 · _5개. 라벨은 영어·ID(한글 폰트 의존 없음)_
- **검증**: 노트북을 처음부터 끝까지 실행했을 때 오류 없음
- **의존**: T10, T11

### T13 [B] LLM 평가셋과 Gemini 구현 · M
- [x] `ml-service/llm/eval/cases.jsonl`: 증상 문장 50~100개 → 정답 구조화 JSON(T11 증상 ID)과 **정답 질환 ID**. 질환 라벨은 T14의 end-to-end 평가에 씁니다
- [x] `LLMProvider` 인터페이스(`extract_symptoms`, `next_questions`, `explain`)와 `GeminiProvider` 구현(JSON 스키마 강제)
- [x] 평가 스크립트: 증상 추출 F1, JSON 파싱 성공률, 평균 지연, 1천 건당 비용
- [x] 위험 요인 3종(`extra_marital_contacts`, `receiving_unsterile_injections`, `family_history`)은 묻지도 추출하지도 않음(SPEC 6절). 프롬프트와 출력 필터로 막고 테스트로 확인
- **검증**: `python -m llm.eval --provider gemini` 실행 시 결과표 출력. 그 결과를 `docs/adr/0001-llm-choice.md`에 기록
- **의존**: T01, T11

### T14 [B] 베이스라인 분류 모델 + ml-service `/predict` · M
- [x] 원핫 또는 TF-IDF + LogisticRegression/LightGBM, 학습·평가 스크립트 · _원핫 + LogisticRegression, `python -m triage.train`_
- [x] 분할: `Training.csv` 중복 제거 → 고유 증상 조합 단위 그룹 분할(train/val/test). 같은 조합이 두 셋에 겹치지 않는지 테스트로 확인. `Testing.csv`는 쓰지 않음
- [x] 위험 요인 3종은 학습·추론 입력에서 항상 0(SPEC 6절)
- [x] 노이즈 테스트셋: 시드 고정, 증상 일부 제거(dropout) + 관련 없는 증상 추가
- [x] end-to-end 평가: T13 평가셋 문장 → LLM 구조화 → 분류 모델 Top-3 정확도와 진료과 추천 정확도 · _`python -m triage.e2e`, 두 Flash-Lite 모두 Top-3 0.932, 진료과 0.983_
- [x] FastAPI `/predict`(T01 계약), 모델 파일은 버전 이름으로 저장 · _계약 스키마로 응답 검증하는 테스트 포함_
- **검증**: `cd ml-service && pytest`. 그룹 분할 테스트셋과 노이즈 테스트셋 모두 Top-3 ≥ 0.80. end-to-end 지표를 기록(이후 T50의 비교 기준)
- **의존**: T01, T10, T11 (end-to-end 평가는 T13)

### T15 [B] 위급 신호 규칙과 회귀 테스트 · S
- [x] `ml-service/safety/red_flags.yaml`: 규칙(증상 조합 → 응급) 과 출처 · _12개, 법령 [별표 1] 항목. 원문 대조는 사람 검수 대기_
- [x] 케이스 테이블 테스트. 위급 케이스는 반드시 `emergency=true` · _응급 25/25, 비응급 5/5_
- **검증**: 위급 케이스 재현율 100%로 테스트 통과
- **의존**: T11

---

## Phase 2 — 통합과 첫 배포 (W3: 11/25–12/01)

### T30 [A] 실제 연동과 지도 · M
- [x] 백엔드의 stub을 실제 ml-service, LLMProvider, Kakao 병원 검색으로 교체. 위급 판정은 규칙 OR LLM · _ml-service·LLM은 HTTP 클라이언트(`TRIAGE_CLIENTS=http`), 위급 = 규칙 OR LLM. 병원 검색은 T21 PR 3·4(#13, #22)의 `/api/hospitals`와 HospitalFinder로 연결_
- [x] 프론트의 Mock을 끄고 실제 API에 연결, 카카오맵에 병원 마커 표시, 브라우저 위치 권한(거부 시 주소 입력) · _실제 API 기본·MSW는 `VITE_USE_MOCK=true`일 때만. 지도·위치는 팀원 HospitalFinder(T21 PR 4) 머지 후 import만 교체_
- [x] LLM 대체 모델 전환: 기본 `GEMINI_MODEL`이 429·5xx로 실패하면 `GEMINI_FALLBACK_MODEL`로 다시 시도(ADR 0001) · _`GeminiProvider._generate`, 결과에 실제 응답 모델(`served_model`) 기록_
- [x] 프롬프트 증상 사전 축소: 전체 131개 대신 입력과 관련된 후보만 보내 **증상 추출 입력 토큰을 지금(평균 2,684)의 절반 이하**로. T13 평가셋으로 F1이 떨어지지 않는지 확인 · _후보 30개(`LLM_CANDIDATE_K=30`, 위급 증상 8개 항상 포함): 입력 토큰 2,684 → 741(−72%), F1 0.968 → 0.954(−0.014, 재현율 0.955 → 0.928), JSON 100%, 추출 p95 10.6 s → 9.2 s. 놓친 9개 중 후보 누락은 3개(눈이 노래지고·땀이 쏟아져요·속이 쓰리고), 나머지 6개는 후보에 있었으나 실행마다 달라지는 응답. `results/gemini-3.5-flash-lite-k30.json`_
- [x] 진행 표시: 요청 직후 로딩과 단계 표시(증상 분석 → 질환 계산 → 설명 작성)
- [x] Playwright E2E: 일반 흐름(대화 → 결과 → 병원 영역), 위급 흐름(HospitalFinder 없음, 119·응급실 링크) · _`cd frontend && npm run e2e`, 백엔드는 `config.e2e_settings`(SQLite, AI stub). CI `e2e` 잡_
- **후속(사용자 승인 2026-11-13, T31 전에 완료)**
  - [x] 위급 설명: `emergency=true`면 설명은 119·가까운 응급실만 안내, "병원·의원·내원·외래·진료를 받" 문구가 있으면 고정 문구로 교체 · _ml-service `/llm/explain`의 `emergency` 필드(계약 v0.3.0, 추가만) + 백엔드 이중 확인, 테스트_
  - [x] LLM 호출 제한 시간(설정값, 약 8 s) → 넘으면 대체 모델, 설명만 기본 문구. 증상 추출이 두 모델 모두 실패하면 503. p95 재측정(단독 20회 + 분당 한도 근처 연속 호출) · _`LLM_TIMEOUT_S=8`, 429면 바로 대체 모델. p95 단독 6.1 s, 연속 호출 5.9 s(최대 11.3 s). `docs/perf/t30-llm-timeout.md`_
  - [x] 증상 일부를 빼고 학습하는 보강(dropout, 시드 고정, 증상 2~3개 표본 포함) + 증상 2~3개 전용 평가 세트, 보강 전후 비교표. 새 버전 이름으로 저장, 기본값 교체는 사용자 결정 · _`dropout-2026.11.0`, 증상 2~3개 Top-3 0.729 → 0.946. 사용자 승인으로 기본값 교체(2026-11-13). `docs/perf/t30-symptom-dropout.md`_
  - [x] 국내에서 드문 질환: 화면 순위 낮춤(가중치 `RARE_DISEASE_WEIGHT`, 추천·기본 0.5) + 안내 문구(`note`), 확률·진료과는 그대로 · _`data/mappings/rare_in_korea.csv`(사용자 확정 필요, REVIEW 0-2), `docs/perf/rare-disease-weight.md`, 계약 0.3.0_
  - [x] 결과 화면: 확률 %·막대 대신 단계 라벨(높음 ≥ 0.7, 보통 ≥ 0.2, 원래 확률 기준) + 드문 질환으로 순서가 바뀐 경우만 "국내 발생 빈도를 반영해 순서를 조정했습니다." · _계약 0.4.0(`likelihood`, `order_adjusted`), 설명에 숫자 % 금지, `docs/perf/likelihood-labels.md`_
- **검증**: "열이 나고 기침과 가래가 나와요"를 입력하면 결과(폐렴 가능성), 진료과(내과·호흡기), 병원 목록·지도까지 전부 뜨고 p95 < 10s(진행 표시는 요청 직후 바로 보임). "가슴이 아프고 식은땀이 나요"를 입력하면 응급 안내(119)가 결과보다 먼저 뜸. Playwright E2E 1개 통과
- **검증 결과(2026-11-16)**: p95 단독 6.1 s·연속 호출 5.9 s(`docs/perf/t30-llm-timeout.md`). 위급 문장 → 119·응급실 안내가 먼저, 병원 목록 없음. Playwright E2E 2개 통과(진짜 HospitalFinder, `/api/hospitals`는 계약 예시로 가짜 응답, Kakao SDK 없이 목록 표시). 시연 문장은 2026-12-08 재선정(화면 규칙 `MIN_DISPLAY_PROB=0.02` 적용 후 실제 Gemini 반복 측정): 일반 메인 무릎·고관절(정형외과), 둘째 요로감염(비뇨의학과), 예비 여드름(피부과), 위급 가슴 통증(`docs/demo/scenarios.md`). 전체 흐름 캡처는 README. **지도는 Kakao 키가 있는 환경(T31)에서 확인 필요**
- **의존**: T13, T14, T15, T20, T21, T22

### T31 [A] 클라우드 배포 + 가이드 · M — **대기: 클라우드 결정 보류(2026-11-16). 배포 서버에서 모델 학습 단계 필요(`python -m triage.train`)**
- [x] 클라우드 후보(GCP 크레딧, AWS 프리티어, Oracle Free ARM)를 비교해 결정 → `docs/adr/0002-hosting.md` · _사용자 결정(2026-12-08): GCP Compute Engine 서울(asia-northeast3), e2-standard-2, Ubuntu 24.04, 30GB_
- [x] VM에 docker compose `core` 프로필을 올리고, Caddy로 HTTPS, 도메인 연결 · _준비 완료: `infra/docker-compose.prod.yml`(Caddy 80·443만 공개, 빌드된 화면, 자동 HTTPS, DuckDNS), 로컬 `localhost`로 확인. 서버 적용은 사람이 가이드대로_ · _배포 완료(2026-12-08): https://medi-path.duckdns.org (GCP 서울)_
- [x] `docs/deploy.md`: 처음 쓰는 사람도 따라 할 수 있는 단계별 가이드(VM 생성, 방화벽, 도커 설치, 배포, 업데이트) · _모델 학습, 백업, 비용 절약, Kakao 도메인 등록, 문제 해결 표 포함. 점검 `infra/scripts/server-check.sh`_
- [ ] (선택) GitHub Actions로 `main` 머지 시 자동 배포
- **검증**: 휴대폰 LTE에서 공개 URL로 접속해 전체 흐름이 동작
- **의존**: T02, T30

### ✅ Checkpoint 2 (12/1): MVP 공개
- [ ] **남음 · T31 대기(클라우드 결정 보류)**: 공개 URL에서 증상 입력부터 결과, 병원 지도까지 동작. 로컬에서는 결과·병원 목록까지 확인(병원 데이터 가짜, 지도 미확인)
- [x] 위급 신호 테스트 100%, CI 통과 · _위급 규칙 응급 25/25, `main` 6740425 CI 성공(2026-11-16)_
- [ ] **남음 · 공개 URL 확인 후**: 이 시점 상태를 `v0.1.0`으로 태그(발표 백업용)

---

## Phase 3 — 데이터 트랙 고도화 (재계획 2026-12-09, [#30 결정](https://github.com/jongha-rdy34/Medi-Path-ai/issues/30#issuecomment-7540695354))

> 담당이 바뀌었습니다. T50은 **@ley-21(필수)**, T53·T51은 **사용자(@jongha-rdy34)**, T60은 **@ley-21(선택)**. 일정은 `tasks/plan.md` "남은 기간 일정".
> **제외(향후 계획)**: T52, T61, T62, Elasticsearch·Logstash(2026-12-11 제외 확정). Flink는 T60(@ley-21)에서만 씁니다. T50은 폐기(2026-12-11), T51은 닫음.

### ~~T50 [@ley-21] AI Hub 증상 설명 → 진료과 분류(KLUE-RoBERTa)~~ · **폐기(2026-12-11)**
> 일반인 59문장 진료과 정확도 **0.627**(현재 서비스 0.966). 서비스에 연결하지 않습니다. 결과·사유: `docs/perf/t50-bert-department.md`
(2026-12-09 변경: 증상→질환이 아니라 **문장 → 진료과**. 데이터는 AI Hub 「초거대 AI 헬스케어 질의응답」 답변 Validation)
- [x] 데이터 준비·노트북·평가 스크립트 준비(엔지니어링 agent) · _`data/aihub/build_symptom_texts.py`(증상 답변만, 질환명 가림, 질환 단위 분할, 진료과 → 심평원 코드), `notebooks/aihub_02_train_bert_department.ipynb`(로컬·Colab, 3080 Ti 권장 배치 32), `ml-service/triage/bert_eval.py`. 브랜치 `feat/triage-model/T50-bert-department` 머지 후 main에서 시작_
- [x] AI Hub 분할 zip(`VL.zip.part*`)을 풀지 않고 바로 읽기 · _`data/aihub/_input.py`, 브랜치 `feat/data-foundation/aihub-zip-input`_
- [ ] AI Hub 본인 계정으로 활용신청, **02.라벨링데이터 › 2.답변 › Validation(VL)만** 받기(원천·질문·필수의료 데이터는 받지 않음, 데이터를 서로 넘기지 않음)
- [x] 3080 Ti에서 노트북 실행 → 결과 0.627(현재 0.966) → 폐기 결정(2026-12-11)
- [ ] 12/11까지 AI Hub 준비가 막히면 노트북 부록의 Kaggle 템플릿 대안으로 전환
- **검증(수락 기준)**: `docs/perf/t50-bert-department.md` 비교표. 일반인 59문장 진료과 정확도를 **현재 서비스 경로(0.966)**와 비교하고 **응급의학과 정답 4건을 뺀 값**도 함께 적음. CPU 추론 p50/p95, 모델 크기, AI Hub 검증 세트(질환 단위 분리) 정확도·macro-F1. 모델 파일은 커밋하지 않고 공유 드라이브로 넘김
- 이전 기준(증상→질환 Top-3 ≥ 0.80, CPU p95 < 300ms)은 이 방식에 맞지 않아 위 기준으로 바꿨습니다.
- **의존**: T14(비교 기준), AI Hub 승인

### ~~T51 [사용자] 진료과 모델 연결~~ · **닫음(2026-12-11, T50 폐기)**
- [ ] T50이 기준을 넘을 때만: `ml-service/triage/`에서 진료과 결정 방식을 설정으로 고를 수 있게 함(제안: `DEPARTMENT_MODEL=sum|text`, 기본 `sum`). 질환 Top-3·위급 판정은 그대로
- [ ] 새 의존성(torch, transformers)·이미지 크기·서버 CPU 지연 확인 후 결정(AGENTS.md 5절)
- 기준 미달이면 연결하지 않고 비교 결과만 발표합니다.
- **검증**: 계약 테스트 통과, 배포 환경에서 두 설정 모두 동작
- **의존**: T50, T31

### T53 [사용자] Spark 배치 + Airflow 재학습 DAG · M · 12/14–12/17
(2026-12-09 엔지니어링 agent가 구현. 브랜치 `feat/data-pipeline/T53-airflow-retrain`. 안내 `docs/pipeline.md`)
- [x] `pipeline/retrain/spark_trainset.py`: Kaggle `Training.csv` → 학습·평가셋(PySpark local). 기존 Python 경로와 행·sha256 일치를 테스트와 실행마다 확인
- [x] `pipeline/airflow/dags/retrain_triage.py`: ingest → build_trainset(Spark) → train → evaluate → promote(조건부) → report. 수동 실행이 기본, 주간은 `RETRAIN_SCHEDULE`
- [x] 승격은 **후보 기록만**(`ml-service/models/registry.json`). 운영 `MODEL_VERSION` 변경은 사람이 함(`docs/pipeline.md` 5절)
- [x] compose `pipeline` 프로필에 Airflow 3.4.0 standalone(배포 compose에는 없음), CI `pipeline`·`pipeline-image` 잡
- [x] compose에서 DAG 1회 실행 성공, 캡처·메모리 `docs/perf/t53-retrain.md`
- **검증**: `pipeline` 프로필에서 DAG를 수동 실행해 성공, 새 모델 버전 파일이 생성됨 → `dropout-2026.12.09-983f70` 생성, 6개 태스크 성공(40.5초), 최대 메모리 2.27 GiB
- **의존**: T14 (이전 의존 T61은 제외됨)

### T60 [@ley-21] 응급실 실시간 병상 · M · **선택, 12/15 중단 기준**
(2026-12-09 범위 축소: Flink·ES 없이 Kafka + DB. 승인 사항은 #30)
(2026-12-11 회의: 1번 "응급실 실시간 스트림 처리"로 확정, Flink 포함. PostgreSQL에서 끝나고 Airflow·HDFS는 2번 사용자 기록용)
- [x] Producer: 국립중앙의료원 응급실 API를 폴링해 Kafka로 보냄. 위치 `pipeline/kafka/`(이번 작업에 한해 @ley-21 위임). 수집 간격은 설정값(서울·경기 10분, 나머지 60분, 하루 648회) · _`pipeline/kafka/er_producer.py`, 브랜치 `feat/hospital-search/T60-er-stream`. 실제 Kafka로는 사람이 로컬 docker에서 확인 필요_
- [x] 소비자·저장·`GET /api/emergency-rooms`는 `backend/hospitals/`. 응급실 병상용 **새 DB 테이블만 추가**(기존 테이블 변경 없음) · _표 `emergency_rooms`와 API는 `feat/hospital-search/T60-er-api`. 소비자는 Flink SQL(`pipeline/flink/er_beds.sql`, 12/11 회의)_
- [x] `contracts/openapi.yaml`에 `/api/emergency-rooms` **추가**(기존 항목 변경 없음, 계약 PR은 @jongha-rdy34 리뷰) · _계약 0.6.0, `feat/hospital-search/T60-er-contract`_
- [x] (선택) 위급 결과 화면의 e-gen 링크를 가까운 응급실 목록(가용 병상, 갱신 시각)으로 교체 · _119 배너 아래에 목록을 추가하고 e-gen 링크는 그대로 둠(`feat/hospital-search/T60-er-ui`)_
- [ ] 공공데이터 키: @ley-21 키는 개발·확인용, 배포 서버는 사용자 키. 키 값은 서버 `.env`에만
- **검증**: 수집 1회 후 API가 병상 수와 갱신 시각을 돌려줌, 계약 테스트 통과. 12/15에 동작하지 않으면 중단하고 T50·발표에 집중
- **의존**: T03, T21, T30

### UI [엔지니어링 agent] 화면 개선 3건 · 12/10–12/16 (사용자 요청 2026-12-10, 기능 동결 12/19 전)
배포 화면에서 추가 질문 3개의 선택지 8개가 질문 구분 없이 한 줄로 나오고, 하나를 누르면 바로 전송돼 다른 질문에 답할 수 없었습니다.
- [x] 1. 추가 질문을 질문별 카드로, 선택은 토글, 여러 질문에 답한 뒤 "답변 보내기"로 한 번에 전송 · _브랜치 `feat/web-frontend/multi-answer`, 계약 0.5.0 `FollowUpQuestion.multi` 추가, 보내는 형식 비교 `docs/perf/multi-answer-format.md`_
- [x] 2. 진료과 바로 고르기(LLM·분류 모델 없이 병원 찾기) · _브랜치 `feat/web-frontend/department-quick-pick`(1 위에서 시작). 기본 10개 + 더 보기, 응급의학과 제외, 뒤로 가기는 브라우저 기록 한 칸_
- [x] 3. 웹 UI 다듬기(디자인 토큰, 접근성, 전후 캡처) · _브랜치 `feat/web-frontend/ui-polish`(2 위에서 시작). 토큰 `frontend/src/styles/tokens.css`, 캡처 `docs/perf/ui-polish/`, 팀원 요청 `docs/review/ui-tokens-hospitalfinder-issue.md`_
- **검증**: 각 브랜치 vitest·lint·tsc·build·E2E 통과, 계약을 바꾸면 백엔드·ml-service 테스트도 통과

### 2026-12-11 팀 회의 후속 [엔지니어링 agent] · 기능 동결 12/19
(결정 요약: `tasks/plan.md` 마지막 절. 개인정보 원칙: AGENTS.md 4절, SPEC 6절)
- [ ] A. 추가 질문 카드마다 "잘 모르겠어요" · 12/12 · _브랜치 `feat/web-frontend/dont-know-option`_
- [ ] B. 증상 추출 근거(evidence, 입력에 없으면 버림) + T13 전후 비교 · 12/14 · _브랜치 `feat/llm-assistant/symptom-evidence`_
- [ ] C. 상담 기록 일 단위 배치(T54): 상담 로그 테이블, 서버 Airflow + Spark + HDFS, `daily_consult_report` DAG · 12/16 · _스키마 승인 후_
- [ ] D. 피드백(도움 여부·실제 방문 진료과·앱 의견), 동의 원문 30일 보관, 확인된 피드백만 재학습 입력 · 12/18 · _스키마 승인 후. 재학습 연결이 빠듯하면 발표에서 "향후 계획"_
- **검증**: 브랜치마다 해당 모듈 테스트·lint 통과. C·D는 새 테이블이라 스키마 초안을 먼저 승인받음(AGENTS.md 5절)

### 제외(향후 계획, 2026-12-09)
- ~~T52 (확장) 소형 LLM QLoRA 실험~~
- ~~T61 증상 이벤트 스트림과 트렌드 대시보드(Kafka `symptom-events`, Flink 10분 윈도)~~
- ~~T62 Airflow 병원정보 일일 갱신 DAG~~
- ~~Elasticsearch·Logstash(심평원 적재, `geo_point` 검색)~~ · 2026-12-11 제외 확정(카카오맵으로 충분)
- T60 응급실 실시간(응급실 API → Producer → Kafka → Flink → PostgreSQL)은 @ley-21 담당으로 진행(2026-12-11)

### ✅ Checkpoint 3 (12/15)
- [x] T50 비교표 완성(기준 통과 여부 포함) · _0.627 < 0.966, 폐기_
- [ ] T60 계속/중단 판단
- [ ] 공개 URL 정상 동작

---

## Phase 4 — 마무리 (W6: 12/16–12/24)

### T70 [사용자 + @ley-21] 기능 동결과 안정화 · S
- [ ] **12/19 기능 동결**: 이후에는 버그 수정만 합니다.
- [ ] E2E 테스트 통과, 공개 URL 점검, `v1.0.0` 태그
- [ ] (제안, @ley-21) 홈 화면 디자인: 위치 칩(현재 위치·권한 요청), 진료과 카드 5×2, 카카오맵 내 주변 병원 카드, 안내 카드, 청록·크림 색 · _브랜치 `feat/web-frontend/T70-home-ui-proposal`, 팀원 리뷰 후 결정. 캡처 `docs/release-patch/v1.0.0/home-proposal/`_
- **의존**: CP3

### T71 [사용자, 엔지니어링 agent 보조] 문서 · S · 12/20–12/23
- [ ] README(소개, 아키텍처 다이어그램, 실행 방법, 스크린샷), ADR 정리
- **의존**: T70

### T72 [사용자 + @ley-21] 발표자료와 시연 · S · 발표 12/24
- [ ] 발표 흐름: 문제 → 데이터·EDA → 모델(베이스라인 대비 BERT 비교, @ley-21) → 서비스 시연 → 파이프라인(Airflow + Spark) → 한계와 안전장치 → 향후 계획(제외 항목)
- [ ] **시연 백업 영상** 녹화(네트워크 장애 대비)
- **의존**: T70
