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

## 2. 연속 요청 제한 (PR #58)

12/16까지는 막는 장치가 없었습니다(운영 사이트에 간격 없이 11번 보냈을 때 모두 처리되고 그만큼 Gemini 한도를 씀).
PR #58에서 메시지 전송(`POST /api/triage/sessions/{id}/messages`)에 분당 제한을 넣었습니다. LLM을 부르기 **전에** 확인합니다.

| 기준 | 기본값(분당) | `.env` 변수 | 이유 |
|---|---|---|---|
| 세션 | 5 | `RATE_LIMIT_SESSION_PER_MIN` | 사람이 답을 고르고 보내는 속도는 분당 2~3회 |
| 접속(IP) | 30 | `RATE_LIMIT_IP_PER_MIN` | SSAFY 강의장은 여러 명이 공인 IP 하나를 같이 써서 느슨하게. 스크립트·새로고침 반복만 막음 |
| 서버 전체 | 15 | `RATE_LIMIT_GLOBAL_PER_MIN` | 메시지 1개 = Gemini 1~2회, 두 모델 합계 분당 30회 안쪽 |

- 넘으면 429 `rate_limited`: "지금 요청이 많아요. 1분 뒤 다시 시도해 주세요." + **다시 시도**. 세션은 바뀌지 않습니다.
- **IP는 저장하지 않습니다.** Redis 키에 IP의 HMAC 값만 쓰고 60초 뒤 사라집니다. DB·파일·로그에는 남지 않습니다.
- 값을 바꾸려면 `.env`에 변수를 넣고 `$DC up -d`. `0`이면 그 기준은 끕니다.
- 막힌 횟수: `docker compose ... logs backend --since 24h --no-log-prefix | grep -o 'rate_limited scope=[a-z]*' | sort | uniq -c`

## 3. 12/22 SSAFY 전체 배포 때 위험

| 위험 | 숫자 | 제안 |
|---|---|---|
| 하루 한도 | 두 모델 합쳐 하루 1,000회 ≈ **결과까지 가는 대화 300~450번** | 1-1 숫자를 첫날 오후에 확인. 넘으면 유료 등급 또는 다음 날까지 안내 |
| 분당 한도 | 두 모델 합쳐 분당 30회 ≈ **분당 대화 10번** | 2절 서버 전체 제한(PR #58)이 Gemini 호출 전에 안내 |
| 동시 처리 | 12/16까지 backend gunicorn `--workers 2`(동기)라 **동시에 2명**만 처리 | **바꿈**: gthread 3 workers × 4 threads = 동시 12명. 로컬 실측(LLM 3초 가정, 8명 동시 전송): 마지막 사람 12.0 s → 3.1 s, 메모리 145 → 205MiB(상한 512MiB). `backend/Dockerfile` |

## 4. 12/22~12/24 SSAFY GMS 전환과 되돌리기

- 서버 연결 시험(12/22, `https://gms.ssafy.io/gmsapi/generativelanguage.googleapis.com/<버전>/models/<모델>:generateContent`, `x-goog-api-key`, 키는 서버 `.env`에만):

  | 모델 | v1beta | v1 |
  |---|---|---|
  | gemini-3.5-flash-lite | 200 | 200 |
  | gemini-3.1-flash-lite | 200 | 200 |

  google-genai 3.1.0은 `<주소>/v1/models/<모델>:generateContent`로 부르므로(`client.py` `get_base_url`, `_api_client.py` 기본 버전 `v1`) `GOOGLE_GENAI_API_VERSION`은 필요 없습니다.
- 전환: **12/22 09:35 KST**, main def8c89로 재빌드하면서 서버 `.env`에 `GOOGLE_GEMINI_BASE_URL=<GMS 주소>`, `GEMINI_API_KEY=<GMS 키>`. 무료 키는 `.env`에 `GEMINI_API_KEY_FREE`로 보관합니다(compose는 이 이름을 읽지 않음).
- 크레딧: GMS 총 30,000 크레딧. 전환 직후 휴대폰으로 증상 1건을 결과까지 입력했을 때 **22 크레딧** 사용(사용자 측정, 1건). 같은 비율이면 약 **1,360건**이 상한이므로, 사용량은 GMS 화면의 남은 크레딧과 1-2 DB 상담 수를 함께 봅니다. 턴이 많은 상담은 더 씁니다.
- 확인: `$DC ps`에서 ml-service가 `healthy`인지, 또는 `$DC exec -T ml-service python -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8001/health').read())"`. ml-service 8001은 서버 밖에 열려 있지 않아 호스트에서 `curl localhost:8001`은 접속되지 않습니다. 그 뒤 상담 1턴을 해 보고 `$DC logs ml-service --since 10m`에 429·4xx가 없는지 봅니다.
- 요청 제한: `RATE_LIMIT_GLOBAL_PER_MIN`(기본 15)은 그대로 둡니다. GMS의 분당 한도는 저장소에 근거가 없어 모릅니다. 오후에 2절 명령으로 센 `rate_limited scope=global`이 많으면 `.env`에서 올리고 `$DC up -d backend`.
- 되돌리기(12/24 발표 직후): `GOOGLE_GEMINI_BASE_URL=`로 비우고 `GEMINI_API_KEY`에 `GEMINI_API_KEY_FREE` 값을 넣은 뒤 `$DC up -d ml-service`. 확인은 위와 같습니다.
- 운영 수치를 읽을 때: **12/22 전환 이후 LLM 호출은 GMS 경유, 그 전은 Google AI Studio 무료 등급**입니다. 응답 시간(p50·p95)을 전환 전후로 비교할 때 이 차이를 함께 적습니다.
