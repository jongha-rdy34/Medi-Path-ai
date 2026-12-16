#!/usr/bin/env bash
# 배포 서버 점검 (T31). 저장소 루트에서 실행합니다. 가이드: docs/deploy.md
#
#   bash infra/scripts/server-check.sh            # 키·컨테이너·health·지도·외부 API
#   bash infra/scripts/server-check.sh --local    # 외부 API 호출 없이(키·컨테이너·health·빌드된 지도 키만)
#
# 등급(2026-12-08)
#   필수(MVP): .env 키, 컨테이너, health, 지도, NMC 병·의원, Kakao 좌표→지역, Gemini → 실패하면 종료 코드 1
#   선택(T60 이후): 심평원 병원정보, NMC 응급실 병상 → WARN만(check-public-apis.sh가 판정)
# 키 값은 출력하지 않습니다(있는지, 빌드에 들어갔는지만).
#
# 2026-12-16: redis·파이프라인 컨테이너(켜져 있을 때)와 디스크·메모리도 봅니다. 디스크 사용률이
#   DISK_WARN_PCT(기본 85)% 이상, 사용 가능 메모리가 MEM_WARN_MB(기본 1024) 미만이면 WARN.
# 시험용 환경변수(평소에는 쓰지 않음): ENV_FILE, SITE_URL(기본 https://$DOMAIN),
#   KAKAO_API_BASE(기본 https://dapi.kakao.com), GEMINI_API_BASE(기본 https://generativelanguage.googleapis.com)
set -uo pipefail

cd "$(dirname "$0")/../.." || exit 1
LOCAL=false
[[ "${1:-}" == "--local" ]] && LOCAL=true
ENV_FILE="${ENV_FILE:-.env}"
KAKAO_API_BASE="${KAKAO_API_BASE:-https://dapi.kakao.com}"
GEMINI_API_BASE="${GEMINI_API_BASE:-https://generativelanguage.googleapis.com}"
COMPOSE=(docker compose --env-file "$ENV_FILE" -f infra/docker-compose.prod.yml)
PIPELINE_COMPOSE=("${COMPOSE[@]}" -f infra/docker-compose.pipeline.yml)
DISK_WARN_PCT="${DISK_WARN_PCT:-85}"
MEM_WARN_MB="${MEM_WARN_MB:-1024}"
failures=0
warnings=0
ok() { printf '  OK    %s\n' "$1"; }
bad() { printf '  FAIL  %s\n' "$1"; failures=$((failures + 1)); }
warn() { printf '  WARN  %s\n' "$1"; warnings=$((warnings + 1)); }
next() { printf '        → %s\n' "$1"; }

# .env에서 값을 읽습니다(파일을 실행하지 않음).
env_value() { grep -E "^$1=" "$ENV_FILE" 2>/dev/null | tail -n 1 | cut -d= -f2-; }

# Format check for one .env value. Prints only the key name and the kind of problem, never the
# value. (2026-12-08: the server had VITE_KAKAO_MAP_JS_KEY=VITE_KAKAO_MAP_JS_KEY=<key>, so the page
# requested sdk.js?appkey=VITE_KAKAO_... and the map failed.) No key-length/charset rule for Kakao
# keys: its documented format could not be confirmed, so none is assumed.
check_value() {
  local key="$1" value="$2" problem=""
  if [[ -z "$value" ]]; then
    problem="비어 있음"
  elif [[ "$value" == "change-me" || "$value" == *"<"*">"* ]]; then
    problem="예시 값(change-me)이 그대로 있음"
  elif [[ "$value" == \"* || "$value" == *\" || "$value" == \'* || "$value" == *\' ]]; then
    problem="값에 따옴표가 있음"
  elif [[ "$value" =~ ^[[:space:]] || "$value" =~ [[:space:]]$ ]]; then
    problem="값 앞뒤에 공백이 있음"
  elif [[ "$value" == "$key"* || "$value" =~ ^(VITE|KAKAO|DATA_GO_KR|GEMINI|DJANGO|POSTGRES)_ ]]; then
    problem="값이 변수 이름으로 시작함(이름=값이 두 번 들어간 듯)"
  elif [[ "$key" == "DOMAIN" && ( "$value" == *"://"* || "$value" == */ ) ]]; then
    problem="DOMAIN은 https:// 와 끝의 / 없이 이름만(예: medi-path.duckdns.org)"
  elif [[ "$key" != "DATA_GO_KR_SERVICE_KEY" && "$value" == *"="* ]]; then
    # data.go.kr "Decoding" keys are base64 and may end with "=="; every other key has no "=".
    problem="값 안에 =가 또 있음"
  fi
  if [[ -z "$problem" ]]; then
    ok "$key 형식 정상"
    return
  fi
  if [[ "$problem" == DOMAIN* ]]; then bad "$problem"; else bad "$key $problem"; fi
  next "nano .env 에서 ${key}=값 한 줄로 고치기(따옴표·공백·변수 이름 없이)"
  if [[ "$key" == VITE_* ]]; then
    next "VITE_ 키는 화면에 빌드되어 들어가므로 고친 뒤 다시 빌드: docker compose --env-file .env -f infra/docker-compose.prod.yml up -d --build"
  fi
}

echo "1. .env 키 (값은 출력하지 않음)"
if [[ ! -f "$ENV_FILE" ]]; then
  bad ".env가 없습니다: cp .env.example .env 후 값을 채우세요"
else
  for key in DOMAIN DJANGO_SECRET_KEY POSTGRES_PASSWORD GEMINI_API_KEY DATA_GO_KR_SERVICE_KEY KAKAO_REST_API_KEY VITE_KAKAO_MAP_JS_KEY; do
    check_value "$key" "$(env_value "$key")"
  done
fi
DOMAIN="$(env_value DOMAIN)"
SITE_URL="${SITE_URL:-https://$DOMAIN}"

echo "2. 컨테이너"
services=(web backend ml-service postgres redis)
# The pipeline (docs/deploy.md 12) is optional: checked only when its airflow container exists.
if [[ -n "$("${PIPELINE_COMPOSE[@]}" ps -q airflow 2>/dev/null)" ]]; then
  COMPOSE=("${PIPELINE_COMPOSE[@]}")
  services+=(namenode datanode airflow)
else
  echo "  (파이프라인 꺼짐: namenode·datanode·airflow 점검 생략)"
fi
for svc in "${services[@]}"; do
  state="$("${COMPOSE[@]}" ps --format '{{.Service}} {{.State}} {{.Health}}' 2>/dev/null | awk -v s="$svc" '$1 == s {print $2, $3}')"
  case "$state" in
    "running healthy" | "running ") ok "$svc: $state" ;;
    "") bad "$svc: 실행 중이 아님" ;;
    *) bad "$svc: $state" ;;
  esac
done
if "${COMPOSE[@]}" exec -T ml-service sh -c 'ls /app/models/*.joblib' >/dev/null 2>&1; then
  ok "모델 파일 있음(models 볼륨)"
else
  bad "모델 파일 없음: docs/deploy.md 4단계(모델 학습)"
fi

echo "3. health"
# DOMAIN=localhost is a local check with Caddy's internal CA: accept it only then.
TLS_OPT=()
[[ "$DOMAIN" == "localhost" ]] && TLS_OPT=(-k)
if [[ -n "$DOMAIN" ]] && curl -fsS "${TLS_OPT[@]}" -m 10 -o /dev/null "$SITE_URL/api/health" 2>/dev/null; then
  ok "$SITE_URL/api/health"
else
  bad "$SITE_URL/api/health 응답 없음(443·인증서·backend 확인)"
fi
if [[ -n "$DOMAIN" ]] && curl -fsS "${TLS_OPT[@]}" -m 10 -o /dev/null "$SITE_URL/" 2>/dev/null; then
  ok "$SITE_URL/ (화면)"
else
  bad "$SITE_URL/ 응답 없음"
fi

echo "4. 지도(Kakao 지도 SDK) — 화면의 '지도를 불러오지 못했어요' 원인 찾기"
map_key="$(env_value VITE_KAKAO_MAP_JS_KEY)"
if [[ -z "$map_key" ]]; then
  bad "VITE_KAKAO_MAP_JS_KEY가 .env에 없음"
  next ".env에 Kakao JavaScript 키를 넣고 다시 빌드: docker compose --env-file .env -f infra/docker-compose.prod.yml up -d --build"
else
  ok "VITE_KAKAO_MAP_JS_KEY가 .env에 있음"
  # Vite inlines the key into the built JS at build time. The key goes in on stdin, so it never
  # appears in the process list or in this output.
  # shellcheck disable=SC2016 # expands inside the container, on purpose
  if printf '%s' "$map_key" | "${COMPOSE[@]}" exec -T web sh -c 'k="$(cat)"; grep -rqF -- "$k" /srv' >/dev/null 2>&1; then
    ok "빌드된 화면(web /srv)에 지도 키가 들어가 있음"
    # A key-name literal such as "VITE_KAKAO_MAP_JS_KEY=..." or "VITE_KAKAO_MAP_JS_KEY" baked in
    # as the key (the app's own error text "VITE_KAKAO_MAP_JS_KEY가 ..." does not match).
    if "${COMPOSE[@]}" exec -T web sh -c "grep -rqE '[\"'\''](VITE|KAKAO)_[A-Z0-9_]+(=|[\"'\''])' /srv" >/dev/null 2>&1; then
      bad "빌드된 화면의 지도 키 자리에 변수 이름(VITE_…)이 들어가 있음(브라우저 요청이 appkey=VITE_… 로 보임)"
      next ".env 값을 고친 뒤 다시 빌드: docker compose --env-file .env -f infra/docker-compose.prod.yml up -d --build"
    fi
  else
    bad "빌드된 화면에 지도 키가 없음(키를 넣기 전에 빌드했거나 다른 키로 빌드함)"
    next "다시 빌드: docker compose --env-file .env -f infra/docker-compose.prod.yml up -d --build"
  fi
  if $LOCAL; then
    echo "  (--local: Kakao SDK 도메인 확인 생략)"
  else
    # Load the SDK as the browser would, from the deployed origin.
    # The meaning of each status was not verifiable from Kakao's docs when this was written
    # (apis.map.kakao.com / developers.kakao.com were unreachable from the authoring sandbox).
    # Assumption: 200 = loader served; 401/403 = key or domain rejected. A 200 does not prove the
    # domain check passed (the SDK may still fail in the browser), so the browser console is the
    # final check. Record the first real result in docs/deploy.md.
    sdk_code="$(curl -s -m 10 -o /dev/null -w '%{http_code}' -H "Referer: https://$DOMAIN/" \
      "$KAKAO_API_BASE/v2/maps/sdk.js?appkey=${map_key}&autoload=false")"
    case "$sdk_code" in
      200) ok "Kakao 지도 SDK 로드 HTTP 200(브라우저에서 계속 안 되면 개발자 도구 콘솔 오류 확인)" ;;
      401 | 403)
        bad "Kakao 지도 SDK HTTP $sdk_code: 도메인 등록 또는 키 불일치"
        next "Kakao 콘솔 → 내 애플리케이션 → 플랫폼 → Web 사이트 도메인에 https://$DOMAIN 이 정확히 있는지, 같은 앱의 JavaScript 키인지 확인(Issue #25)"
        ;;
      *) bad "Kakao 지도 SDK HTTP $sdk_code(네트워크 또는 Kakao 응답 확인)" ;;
    esac
  fi
fi

if $LOCAL; then
  echo "(--local: 외부 API 점검 생략)"
else
  echo "5. 외부 API (각 1회)"
  public_out="$(bash infra/scripts/check-public-apis.sh 2>&1)"
  public_rc=$?
  summary="$(printf '%s\n' "$public_out" | grep -E '^필수 실패' | tail -n 1)"
  public_warn="$(printf '%s\n' "$summary" | sed -nE 's/.*선택 경고 ([0-9]+)건.*/\1/p')"
  if [[ $public_rc -eq 0 ]]; then
    ok "공공데이터포털 필수(NMC 병·의원) 정상"
  else
    bad "공공데이터포털 필수(NMC 병·의원): bash infra/scripts/check-public-apis.sh 로 자세히 확인"
  fi
  if [[ "${public_warn:-0}" != "0" ]]; then
    warn "공공데이터포털 선택 API ${public_warn}건 실패(심평원·응급실 병상, T60 이후용. MVP 영향 없음)"
  fi

  kakao_key="$(env_value KAKAO_REST_API_KEY)"
  # 서울시청 좌표(실제 사용자 위치 아님)
  code="$(curl -s -m 10 -o /dev/null -w '%{http_code}' -H "Authorization: KakaoAK ${kakao_key}" \
    "$KAKAO_API_BASE/v2/local/geo/coord2regioncode.json?x=126.978&y=37.5665")"
  if [[ "$code" == "200" ]]; then ok "Kakao 좌표→지역 변환"; else bad "Kakao 좌표→지역 변환 HTTP $code(REST 키·앱 설정 확인)"; fi

  gemini_key="$(env_value GEMINI_API_KEY)"
  code="$(curl -s -m 10 -o /dev/null -w '%{http_code}' -H "x-goog-api-key: ${gemini_key}" \
    "$GEMINI_API_BASE/v1beta/models?pageSize=1")"
  if [[ "$code" == "200" ]]; then ok "Gemini API"; else bad "Gemini API HTTP $code(키 확인)"; fi
fi

echo "6. 디스크·메모리"
mem_total="$(free -m | awk '/^Mem:/ {print $2}')"
mem_avail="$(free -m | awk '/^Mem:/ {print $7}')"
if (( mem_avail < MEM_WARN_MB )); then
  warn "CPU $(nproc)개, 메모리 전체 ${mem_total}MiB, 사용 가능 ${mem_avail}MiB(${MEM_WARN_MB}MiB 미만)"
  next "컨테이너별 사용량은 아래 표, 상한은 docs/perf/server-memory.md"
else
  ok "CPU $(nproc)개, 메모리 전체 ${mem_total}MiB, 사용 가능 ${mem_avail}MiB"
fi
disk_pct="$(df -P / | awk 'NR == 2 {gsub("%", "", $5); print $5}')"
disk_left="$(df -h / | awk 'NR == 2 {print $4}')"
if (( disk_pct >= DISK_WARN_PCT )); then
  warn "디스크 / ${disk_pct}% 사용(남은 ${disk_left})"
  next "오래된 이미지·빌드 캐시 정리: docker image prune -f && docker builder prune -f"
else
  ok "디스크 / ${disk_pct}% 사용(남은 ${disk_left})"
fi
echo "  컨테이너 메모리(이름 사용량 / 상한 CPU):"
docker stats --no-stream --format '{{.Name}} {{.MemUsage}} {{.CPUPerc}}' 2>/dev/null | sed 's/^/        /'

echo
echo "필수 실패 ${failures}건 / 선택 경고 ${warnings}건"
[[ $failures -eq 0 ]]
