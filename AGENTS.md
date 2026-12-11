# AGENTS.md: AI 코딩 에이전트 작업 규칙

이 저장소에서 작업하는 모든 AI 에이전트(Claude Code 등)와 사람이 따르는 규칙입니다.
무엇을 만드는지는 `SPEC.md`, 일정은 `tasks/plan.md`, **작업 지시서는 `tasks/todo.md`** 입니다. 작업 전에 이 순서로 읽으세요.

## 1. 프로젝트 한 줄 요약
사용자가 증상을 자연어로 입력하면 가능성 높은 질환 Top-3, 권장 진료과, 주변 병원을 **안내**하는 웹 서비스입니다.
스택: Django + DRF(backend), FastAPI(ml-service), Vue 3 + Vite + TS(frontend), PostgreSQL, docker compose. 병원 검색은 공공데이터 + 카카오맵. Elasticsearch·Logstash는 **제외**(2026-12-11, 카카오맵으로 충분).

## 2. 모듈 경계: 자기 모듈 폴더만 수정합니다

| Module id | 폴더 | 담당 |
|---|---|---|
| `api-contract` | `contracts/` | A 작성, B 리뷰 (공동) |
| `platform` | `infra/`, `.github/`, `docs/github-setup.md`, `docs/api-keys.md` | A |
| `data-foundation` | `data/` | B |
| `triage-model` | `ml-service/` (모델·추론) | B |
| `llm-assistant` | `ml-service/llm/`, `ml-service/safety/` | B |
| `hospital-search` | `prototypes/kakao-hospital-search/`, `backend/hospitals/`, `frontend/src/features/hospitals/` (NMC 공공데이터 + 카카오맵, T21) | **@ley-21** (hospital-search agent) |
| `backend-api` | `backend/` | A |
| `web-frontend` | `frontend/` | A |
| `data-pipeline` | `pipeline/` (kafka·flink: A / spark·airflow: B) | A + B |

- **팀원 전용 폴더(@ley-21)**: `prototypes/kakao-hospital-search/`, `backend/hospitals/`, `frontend/src/features/hospitals/`.
  **엔지니어링 agent와 hospital-search agent는 서로의 전용 폴더를 수정하지 않습니다.** 필요한 변경은 GitHub Issue로 요청합니다.
- **위임(2026-12-09, [#30 결정](https://github.com/jongha-rdy34/Medi-Path-ai/issues/30#issuecomment-7540695354))**
  | 범위 | 누가 고칠 수 있나 | 조건 |
  |---|---|---|
  | `pipeline/kafka/` (응급실 병상 producer, T60) | **@ley-21** | 이번 작업에 한함. 소비자·저장·`GET /api/emergency-rooms`는 `backend/hospitals/` |
  | `data/aihub/build_symptom_texts.py`, `notebooks/aihub_02_*`, `ml-service/triage/bert_eval.py` (T50) | 엔지니어링 agent와 **@ley-21** 모두 | T50 범위만. 같은 폴더의 다른 파일은 기존 담당대로 |
  | 응급실 병상 **새 DB 테이블** 추가, `contracts/openapi.yaml`에 `/api/emergency-rooms` **추가** | @ley-21 | 승인됨. 기존 테이블·계약 항목은 바꾸지 않음. 계약 PR은 @jongha-rdy34 리뷰 |
- **연결 지점**
  | 파일 | 담당 |
  |---|---|
  | `backend/config/settings.py`의 `INSTALLED_APPS` 한 줄, `backend/config/urls.py`의 `include` 한 줄 | 팀원(@ley-21). 이 두 줄만 고칩니다 |
  | `.env.example`(`DATA_GO_KR_SERVICE_KEY`, `KAKAO_REST_API_KEY`, `VITE_KAKAO_MAP_JS_KEY`), `infra/docker-compose.yml`의 키 전달, `docs/api-keys.md` | 엔지니어링 agent. 팀원은 필요한 변경을 Issue로 요청합니다 |
- **계약 변경 예고**: 팀원이 T21 PR 2에서 `contracts/openapi.yaml`의 `Hospital`·`HospitalSearchResponse`·`/api/hospitals`를 NMC 공공데이터 기준으로 바꿉니다(필드는 PR 2에서 확정). 그 PR이 머지되기 전에는 다른 사람이 이 스키마를 고치지 않습니다.
- **병원 검색 접점(W2)**: 결과 화면(T20)에는 `<HospitalFinder :department="권장 진료과 코드" />` 자리만 둡니다. 컴포넌트가 아직 없으면 같은 props의 임시 컴포넌트를 `frontend/src/features/hospitals/` **밖**에 두고 나중에 import 경로만 바꿉니다. 백엔드(T22)도 병원 검색을 직접 구현하지 않고, stub은 `backend/hospitals/` 밖에 둡니다.
- 태스크가 지정한 모듈 폴더 밖의 파일은 수정하지 않습니다. 꼭 필요하면 PR 설명에 이유를 적고 해당 담당자에게 리뷰를 받습니다.
- **공동 소유 파일**: `contracts/*`, `infra/docker-compose.yml`. 바꾸는 PR은 반드시 상대방이 리뷰합니다.
- 다른 모듈은 `contracts/`의 계약만 보고 연동합니다. 상대 모듈 내부 구현에 의존하지 않습니다.

## 3. Git 규칙
- 트렁크 기반: `main`은 항상 실행 가능한 상태입니다. 브랜치는 1~3일 안에 머지합니다.
- **태스크 1개 = 브랜치 1개 = PR 1개.** 브랜치 이름: `feat/<module-id>/T<번호>-<짧은-설명>`
  - 예: `feat/hospital-search/T21-nmc-backend`
- 커밋: Conventional Commits(`feat:`, `fix:`, `docs:`, `test:`, `chore:`, `refactor:`). 한 커밋에는 논리적 변경 하나만 담습니다.
- **에이전트는 `main`에 직접 push하지 않습니다. 머지는 사용자가 확인한 뒤 수행합니다.** (2026-11-11)
  1. 태스크마다 브랜치에서 작업하고, 검증을 마치면 **브랜치만** push합니다.
  2. 보고에 브랜치 이름, compare 링크(`https://github.com/jongha-rdy34/Medi-Path-ai/compare/main...<브랜치>`), 변경 요약, 검증 결과를 담습니다.
  3. 사용자가 확인한 뒤 PR을 만들어 머지합니다(필수 승인 0, `ci-ok` 필수).
  4. 머지가 확인되면 `git pull` 후 다음 태스크로 넘어갑니다.
  5. 다음 태스크가 아직 머지되지 않은 브랜치에 의존하면 그 브랜치에서 새 브랜치를 따고, 보고에 의존 관계를 적습니다. 의존하지 않으면 `main`에서 시작합니다.
- PR 전에 에이전트 리뷰(`/review`)를 한 번 돌립니다.
- 태스크를 끝내면 `tasks/todo.md`의 체크박스를 같은 PR에서 갱신합니다.

## 4. 절대 하지 않을 것
- **API 키·비밀값 커밋 금지.** 비밀값은 `.env`에만 두고, 키 이름만 `.env.example`에 적습니다.
- **원본 데이터 커밋 금지.** `data/raw/`는 gitignore 대상입니다. 받는 스크립트만 커밋합니다.
- **원문 저장 원칙(2026-12-11 팀 회의, 사용자 확정)**
  - 사용자 입력 원문 **전체는 기본적으로 저장하지 않습니다.**
  - 증상 근거 조각(증상 ID별 `evidence`, 30자 이내)은 **개인정보를 가린 뒤** 저장합니다.
  - 원문 전체는 사용자가 **동의한 경우에만** 개인정보를 가린 뒤 **30일** 보관하고 자동 삭제합니다.
  - 앱 의견(자유 서술 피드백)은 개인정보를 가린 뒤 저장하고, HDFS 저장·분석에 씁니다.
  - **좌표, IP, 화면에서 숨긴 민감 질환 이름은 어디에도 저장하지 않습니다.** 위에서 저장한 것은 LLM에 다시 보내지 않습니다.
  - 가리기(마스킹) 공통 규칙: 전화번호, 이메일, 주민등록번호, 카드번호, 상세 주소 형태. 정규식 하나를 공유하고 테스트를 붙입니다.
  - 그 밖에 저장할 수 있는 것은 익명화한 **구조화 증상(표준 증상 ID)** 과 **시군구 단위 지역**입니다. 로그와 Kafka에는 원문을 남기지 않습니다.
- **"진단" 표현 금지.** 결과는 "가능성 있는 질환", "권장 진료과", "안내"로 표현합니다.
  예외: 의료 고지 문구("의학적 진단이 아니며 정확한 판단은 의료진에게 받아야 합니다")
- LLM API에 개인 식별 정보(이름, 연락처, 정확한 주소·좌표 등)를 보내지 않습니다.
- 위험 요인(성 접촉 이력, 비위생적 주사 이력, 가족력)은 결정이 날 때까지 묻지도 추출하지도 않고, 모델 입력에서 항상 0으로 둡니다(SPEC 6절).
- 위급 신호 판정을 LLM에만 맡기지 않습니다. 규칙 기반 체크와 OR로 묶습니다.

## 5. 먼저 물어볼 것
DB 스키마 변경, 새 외부 의존성 추가, 모델 교체 기준 변경, `contracts/`의 하위 호환을 깨는 변경

## 6. 완료의 정의
- 태스크의 **수락 기준과 검증 명령을 실제로 실행**하고, 출력으로 증명합니다. "아마 될 것"은 완료가 아닙니다.
- 로직을 바꾸면 테스트를 먼저 씁니다(실패 확인 → 구현 → 통과).
- 외부 라이브러리 설정은 공식 문서를 확인하고, 출처 URL을 커밋 메시지나 주석에 남깁니다.
- SPEC에 없는 기능은 추가하지 않습니다. 모호하면 가정을 적고 진행하되, 큰 결정은 멈추고 묻습니다.

## 7. 명령어
```
전체 실행:     cp .env.example .env   # 최초 1회
               docker compose --env-file .env -f infra/docker-compose.yml --profile core up --build
               # health: http://localhost:8000/api/health, http://localhost:8001/health, http://localhost:5173/
백엔드 테스트: cd backend && pip install -r requirements-dev.txt && pytest && ruff check .
ML 테스트:     cd ml-service && pip install -r requirements-dev.txt && pytest && ruff check .
프론트:        cd frontend && npm ci && npm run dev / npm run test / npm run check:lint / npm run build
계약 검사:     npx @redocly/cli lint contracts/openapi.yaml contracts/ml-service.openapi.yaml
```
CI(`.github/workflows/ci.yml`)가 바뀐 경로별로 같은 명령을 실행합니다. 의존성은 정확한 버전으로 고정합니다.
