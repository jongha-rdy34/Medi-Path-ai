# LLM 사용량 확인과 연속 요청 제한 (2026-12-16)

배포 일정: 12/19 v1.0.0(우리반·지인), 12/22 v1.1.0(SSAFY 전체).
Gemini 무료 등급은 **모델마다 분당 15회·하루 500회**입니다(기본 `gemini-3.5-flash-lite`, 대체 `gemini-3.1-flash-lite`).
대화 1번에 Gemini를 2~4회 부릅니다(증상 추출 1, 추가 질문 0~1, 설명 1, 답변 턴마다 추출 1).

한도·시간 초과 때 화면은 `docs/perf/llm-limit-screen.md`에 정리했습니다(PR #51).

## 1. 하루 LLM 호출 수 확인

관리 화면은 따로 없습니다. 아래 세 가지 중 하나로 봅니다. 명령은 서버의 `~/medipath`에서 실행합니다.

### 1-1. ml-service 로그 (가장 정확, 재시작 전까지만)

ml-service는 Gemini를 부르는 `/llm/*` 요청마다 접근 로그를 한 줄 남깁니다(uvicorn 기본값). 대체 모델로 넘어가면 `llm_fallback` 줄이 하나 더 남습니다. 로그에는 문장·사용자 IP가 없습니다(backend 컨테이너 주소만).

```bash
L="docker compose --env-file .env -f infra/docker-compose.prod.yml logs ml-service --since 24h --no-log-prefix"
$L | grep -c '"POST /llm/'                                        # 기본 모델 호출 수(24시간)
$L | grep -o 'llm_fallback .*cause=[a-z0-9]*' | sort | uniq -c   # 대체 모델 호출 수와 원인(429·timeout·5xx)
$L | grep -c 'llm_unavailable'                                    # 두 모델 모두 실패 → 사용자에게 "잠시 후 다시 시도"
```

- 기본 모델 하루 호출 수 ≈ 첫 줄, 대체 모델 ≈ 둘째 줄 합계. 각각 500에 가까워지면 그날은 오류가 늘어납니다.
- `docker compose up --build`로 ml-service를 다시 만들면 그 전 로그는 사라집니다. 날짜별로 남기려면 매일 한 번 위 숫자를 기록합니다.

### 1-2. DB 상담 기록 (추정, 날짜별로 남음)

결과까지 간 대화 수입니다. LLM 호출 수는 대략 **상담 수 × 2 + 턴 수**입니다(결과 전에 그만둔 대화는 빠지므로 하한).

```bash
docker compose --env-file .env -f infra/docker-compose.prod.yml exec -T postgres sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"' <<'SQL'
SELECT (hour_bucket AT TIME ZONE 'Asia/Seoul')::date AS day, count(*) AS consults, sum(turns) AS turns
FROM consult_log WHERE source = 'live' GROUP BY 1 ORDER BY 1 DESC LIMIT 7;
SQL
```

같은 숫자가 매일 아침 `daily_consult_report` 리포트의 "상담 수"에도 나옵니다(`https://<OPS_DOMAIN>/airflow/`).

### 1-3. Google AI Studio (공식 수치)

API 키를 만든 Google 계정으로 AI Studio에 로그인해 사용량·한도 화면에서 모델별 요청 수와 429 수를 봅니다. 서버 로그가 지워져도 남고, 두 모델이 따로 나옵니다. (화면 위치는 Google이 자주 바꿔서 이 문서에는 경로를 적지 않았습니다.)

## 2. 연속 요청 제한: 지금은 없음 → 제안

지금은 같은 사람이 짧은 시간에 여러 번 보내도 막는 장치가 없습니다(DRF throttle, Caddy rate limit 모두 없음).
12/16 운영 사이트에 간격 없이 11번 보냈을 때 모두 처리됐고, 그만큼 Gemini 한도를 썼습니다.

### 제안 (구현하지 않음, 승인 필요)

| 항목 | 내용 |
|---|---|
| 위치 | backend `POST /api/triage/sessions/{id}/messages`에서 LLM을 부르기 **전** |
| 저장 | 이미 있는 Redis(Django cache)에 카운터만. `cache.add(key, 0, 60)` + `cache.incr(key)`, **TTL 60초**. DB·파일·로그에는 아무것도 남기지 않음 |
| 세션 기준 | 키 `rl:s:{session_id}`, **분당 5회**. 사람이 답을 고르고 보내는 속도는 분당 2~3회 |
| IP 기준 | 키 `rl:ip:{HMAC(IP, CONSULT_HASH_KEY) 앞 16자}`. IP 원문은 키에도 넣지 않음. **분당 30회**. SSAFY 강의장은 여러 명이 공인 IP 하나를 같이 쓰므로, IP 기준은 스크립트·새로고침 반복만 막는 느슨한 값이어야 함 |
| 서버 전체 | 키 `rl:llm:{분}`, **분당 25회**(두 모델 합계 30회보다 조금 낮게). 넘으면 Gemini를 부르지 않고 바로 안내 |
| 응답 | 429 `rate_limited`, 문구 "지금 요청이 많아요. 1분 뒤 다시 시도해 주세요." 화면은 지금 코드 그대로 이 문구와 **다시 시도** 버튼을 보여 줌 |
| 사용자 IP 읽기 | backend는 Caddy 뒤에 있어 `REMOTE_ADDR`가 web 컨테이너 주소입니다. Caddy가 넣는 `X-Forwarded-For`의 마지막 값을 씁니다(배포 전 실제 헤더 확인 필요) |
| 바꿀 곳 | `backend/triage/views.py`(+ 작은 `ratelimit.py`), 테스트, `contracts/openapi.yaml`에 429 응답 **추가**(하위 호환) |
| 작업량 | 테스트 포함 반나절. 새 의존성 없음 |

계약에 응답을 추가하는 변경이라 AGENTS.md 5절에 따라 먼저 승인을 받습니다. 12/19 동결 뒤라면 v1.1.0(12/22) 전에 넣는 것을 제안합니다.

## 3. 12/22 SSAFY 전체 배포 때 위험

| 위험 | 숫자 | 제안 |
|---|---|---|
| 하루 한도 | 두 모델 합쳐 하루 1,000회 ≈ **결과까지 가는 대화 300~450번** | 1-1 숫자를 첫날 오후에 확인. 넘으면 유료 등급 또는 다음 날까지 안내 |
| 분당 한도 | 두 모델 합쳐 분당 30회 ≈ **분당 대화 10번** | 2절 서버 전체 제한으로 Gemini 호출 전에 안내 |
| 동시 처리 | backend gunicorn `--workers 2`(동기). 한 메시지가 최대 40초쯤 걸리면 **동시에 2명**만 처리하고 나머지는 기다림 | `--workers 3 --threads 4`(gthread)로 바꾸는 것을 검토(메모리 실측 backend 119MiB / 상한 512MiB). 별도 승인 후 |
