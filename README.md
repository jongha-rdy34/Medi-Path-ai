# MediPath (메디패스)

**증상에서 진료까지, 더 나은 의료 선택의 시작**

증상을 평소 말하듯 입력하면 **어느 진료과로 가야 하는지**와 **지금 갈 수 있는 주변 병원**을 알려 주는 웹 서비스입니다. 위급해 보이면 119와 가까운 응급실을 먼저 안내합니다.

**서비스: https://medi-path.duckdns.org** · 최신 릴리스 [v1.1.0](https://github.com/jongha-rdy34/Medi-Path-ai/releases/tag/v1.1.0) (2026-12-22)

> **의료 고지**: MediPath의 결과는 의학적 진단이 아니며 참고용 안내입니다. 정확한 진단과 치료는 의료진에게 받으세요.
> 가슴 통증, 호흡곤란, 의식 저하 같은 위급 증상이 있으면 바로 119에 전화하세요.

## 프로젝트 단계

| | 기간 | 만든 사람 | 코드와 기록 |
|---|---|---|---|
| **SSAFY 관통 프로젝트** | 2026-11 ~ 2026-12-24 발표 | 2인 팀 | 태그 [`v1.1.0`](https://github.com/jongha-rdy34/Medi-Path-ai/tree/v1.1.0) · [발표 버전 기록](docs/releases/v1.1.0-ssafy.md) |
| **개인 프로젝트** | 발표 이후 | [@jongha-rdy34](https://github.com/jongha-rdy34) | `main` · 이 문서 |

## 화면

| 증상 입력 | 추가 질문 | 권장 진료과와 병원 | 위급 안내 |
|---|---|---|---|
| <img src="docs/readme/1-home.png" width="200" alt="첫 화면: 증상 입력창과 증상 칩"> | <img src="docs/readme/2-questions.png" width="200" alt="시작 시점과 함께 있는 증상을 묻는 질문 카드"> | <img src="docs/readme/3-result.png" width="200" alt="권장 진료과 정형외과, 근거 증상, 가능성 있는 질환"> | <img src="docs/readme/4-emergency.png" width="200" alt="119 전화 버튼과 응급의료포털 버튼"> |

v1.1.0 코드를 로컬에서 고정 응답(stub AI)으로 찍은 화면입니다.

## 주요 기능

- **증상 → 진료과**: 문장에서 증상을 찾고, 권장 진료과와 가능성 있는 질환을 근거 증상과 함께 보여 줍니다. 가능성은 숫자 대신 높음·보통·낮음으로 표시합니다.
- **추가 질문**: 정보가 부족할 때만 묻고, 이미 답한 내용은 다시 묻지 않습니다.
- **위급 판정**: 규칙 12개와 LLM 중 하나라도 위급하다고 보면 119와 응급실을 안내합니다.
- **병원 찾기**: 진료과와 위치에 맞는 병원을 지도, 오늘 진료시간, 전화, 길찾기와 함께 보여 줍니다.
- **실시간 응급실**: 가까운 응급실을 가용 병상순으로 보여 줍니다.
- **운영 리포트**: 상담과 피드백을 매일 01:00(KST)에 모아 다음 개선에 씁니다.

## 동작 방식

```mermaid
flowchart LR
    U[사용자] --> W[Vue 3 화면<br/>Caddy HTTPS]
    W --> B[Django API]
    B --> M[FastAPI ml-service]
    M --> G[Gemini<br/>증상 추출·설명]
    M --> C[분류 모델<br/>로지스틱 회귀]
    M --> R[위급 규칙 12개]
    B --> H[공공데이터·Kakao<br/>병원, 응급실, 지역]
    B --> P[(PostgreSQL)]
    B --> D[(Redis)]
    P --> A[Airflow + Spark]
    A --> F[(HDFS<br/>일일 리포트)]
```

1. Gemini가 문장에서 증상을 고릅니다. 근거가 입력 문장에 없는 증상은 버립니다.
2. 위급 규칙을 확인합니다. LLM이 놓쳐도 규칙은 따로 작동합니다.
3. 분류 모델이 질환별 가능성을 계산하고, 매핑 표로 진료과를 정합니다.
4. 결과 설명을 만들고 주변 병원을 연결합니다.

| 영역 | 기술 |
|---|---|
| 화면 | Vue 3, TypeScript, Vite, Pinia, Kakao Maps |
| 백엔드 | Django 5.2, Django REST Framework, PostgreSQL, Redis |
| AI | FastAPI, scikit-learn, Gemini 3.5 Flash-Lite (대체 3.1 Flash-Lite) |
| 데이터 | Airflow, PySpark, HDFS (Kafka·Flink 응급실 수집은 로컬 구성만) |
| 운영 | Docker Compose, Caddy, GCP Compute Engine, GitHub Actions |

## 검증 결과

| 항목 | 결과 | 근거 |
|---|---|---|
| 증상이 2~3개뿐일 때 질환 Top-3 (317건) | 0.729 → **0.946** (증상 일부를 가린 학습 데이터 추가) | [증상 dropout](docs/perf/t30-symptom-dropout.md) |
| 문장 → 진료과 (가상 문장 59개) | **0.966** (모델이 다루는 41종 안의 문장) | [증상 dropout](docs/perf/t30-symptom-dropout.md) |
| 문장 → 진료과, BERT 비교 | 0.627이라 채택하지 않음 | [BERT 비교](docs/perf/t50-bert-department.md) |
| 결과 품질 회귀 14건 (3회씩) | 2/3/2건 → **11/11/11건** 통과 | [v1.1.0 회귀](docs/perf/regression-v1.1.0/README.md) |
| 서버 메모리 (파이프라인 동시 실행) | 최대 2,853 MiB / 16 GB | [서버 메모리](docs/perf/server-memory.md) |

회귀 14건은 수정에 사용한 사례이므로 새로운 문장에 대한 성능을 뜻하지 않습니다.

## v1.1.0 이후 개발

`main`에 있고 **아직 릴리스하지 않은** 변경입니다.

- **공개 피드백 반영**: 진료과를 직접 말한 경우, 아이의 외상, 머리 외상 등을 고쳤습니다. 회귀 20건 중 17건을 통과했습니다(수정 전 12건). → [v1.1.1 회귀](docs/perf/regression-v1.1.1/README.md)
- **주의 단계**: 위급은 아니지만 빨리 진료받아야 하는 질환이 후보에 있으면 따로 안내합니다. "지금 확인"과 "빠른 진료" 두 단계입니다. → [설계](docs/review/v1.2-caution-tier.md)
- **모델 확대 실험**: 질환을 41종에서 512종으로 늘린 모델을 만들어 비교하고 있습니다. 서비스에는 아직 쓰지 않습니다. → [재학습 결과](docs/perf/v1.2-e3/README.md)

## 알려진 한계와 다음 단계

- **다루는 범위가 좁습니다.** 서비스 모델은 질환 41종, 증상 131개이며 안과·산부인과·정신건강의학과 질환이 없습니다. 분야를 고르게 섞은 개발용 50문장에서는 진료과 정확도가 54%였습니다.
- **구조를 다시 정하고 있습니다.** 같은 50문장에서 Gemini에게 진료과를 바로 물은 방식은 모두 맞혔습니다(허용 진료과 포함). 개발용 결과라서, 따로 보관한 100문장으로 확인한 뒤 정합니다. → [v1.2 기준값](docs/perf/v1.2-baseline/README.md)
- **학습 데이터는 공개 합성 데이터입니다.** 실제 환자 기록으로 검증하지 않았습니다.

## 개인정보

- 입력 원문 전체는 기본적으로 저장하지 않습니다. 동의한 경우에만 개인정보를 가린 뒤 30일 보관합니다.
- 증상 근거 조각(30자 이내)과 앱 의견은 개인정보를 가린 뒤 저장합니다.
- 좌표, IP, 화면에서 숨긴 민감 질환 이름은 저장하지 않습니다.
- 입력한 문장은 증상 분석을 위해 Google Gemini로 전송됩니다.

## 로컬 실행

Docker가 필요합니다. API 키 발급 방법은 [docs/api-keys.md](docs/api-keys.md)에 있습니다.

```bash
cp .env.example .env
```

```bash
docker compose --env-file .env -f infra/docker-compose.yml --profile core up --build
```

- 화면: http://localhost:5173
- 백엔드 상태: http://localhost:8000/api/health
- ml-service 상태: http://localhost:8001/health

## 폴더와 문서

| 위치 | 내용 |
|---|---|
| `frontend/`, `backend/`, `ml-service/` | 화면, API, 증상 추출·분류·위급 규칙 |
| `pipeline/`, `infra/` | 일일 리포트·재학습, 배포 구성 |
| [`contracts/`](contracts/) | API 계약(OpenAPI) |
| [`data/README.md`](data/README.md) | 데이터 출처와 처리 방식 |
| [`SPEC.md`](SPEC.md) | 요구사항, 모듈 경계, 안전 원칙 |
| [`docs/deploy.md`](docs/deploy.md), [`docs/pipeline.md`](docs/pipeline.md) | 서버 배포, 데이터 파이프라인 |
| [`docs/troubleshooting.md`](docs/troubleshooting.md) | 문제 해결 기록 |
| [`docs/perf/`](docs/perf/) | 성능·품질 측정 기록 |
| [`docs/releases/`](docs/releases/) | 발표 버전(v1.1.0) 기록 |
| [`AGENTS.md`](AGENTS.md) | 사람과 AI 에이전트의 작업 규칙 |

## 만든 사람

| | 담당 |
|---|---|
| [@jongha-rdy34](https://github.com/jongha-rdy34) | v1.1.0까지 기획, 백엔드·AI, 데이터 파이프라인, 서버 배포·운영, 피드백 관리. **발표 이후 전체** |
| [@ley-21](https://github.com/ley-21) | v1.1.0까지 병원 찾기, 실시간 응급실, 화면 디자인, BERT 비교 실험 |
