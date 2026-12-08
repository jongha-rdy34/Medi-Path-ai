#!/usr/bin/env bash
# 배포 서버 점검 (T31). 저장소 루트에서 실행합니다. 가이드: docs/deploy.md
#
#   bash infra/scripts/server-check.sh            # 키·컨테이너·health·외부 API 1회씩
#   bash infra/scripts/server-check.sh --local    # 외부 API 호출 없이(키·컨테이너·health만)
#
# 키 값은 출력하지 않습니다(있는지만 확인). 외부 호출은 각 1회:
#   공공데이터포털(check-public-apis.sh 재사용), Kakao 좌표→지역 변환, Gemini 모델 목록.
# 종료 코드: 0 모두 정상 / 1 하나 이상 실패
set -uo pipefail

cd "$(dirname "$0")/../.."
LOCAL=false
[[ "${1:-}" == "--local" ]] && LOCAL=true
COMPOSE=(docker compose --env-file .env -f infra/docker-compose.prod.yml)
failures=0
ok() { printf '  OK    %s\n' "$1"; }
bad() { printf '  FAIL  %s\n' "$1"; failures=$((failures + 1)); }
warn() { printf '  WARN  %s\n' "$1"; }

# .env에서 값을 읽습니다(파일을 실행하지 않음).
env_value() { grep -E "^$1=" .env 2>/dev/null | tail -n 1 | cut -d= -f2-; }

echo "1. .env 키 (값은 출력하지 않음)"
if [[ ! -f .env ]]; then
  bad ".env가 없습니다: cp .env.example .env 후 값을 채우세요"
else
  for key in DOMAIN DJANGO_SECRET_KEY POSTGRES_PASSWORD GEMINI_API_KEY DATA_GO_KR_SERVICE_KEY KAKAO_REST_API_KEY VITE_KAKAO_MAP_JS_KEY; do
    value="$(env_value "$key")"
    if [[ -z "$value" || "$value" == "change-me" ]]; then bad "$key 비어 있음(또는 change-me)"; else ok "$key 있음"; fi
  done
fi
DOMAIN="$(env_value DOMAIN)"

echo "2. 컨테이너"
for svc in web backend ml-service postgres; do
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
if [[ -n "$DOMAIN" ]] && curl -fsS "${TLS_OPT[@]}" -m 10 -o /dev/null "https://$DOMAIN/api/health" 2>/dev/null; then
  ok "https://$DOMAIN/api/health"
else
  bad "https://$DOMAIN/api/health 응답 없음(443·인증서·backend 확인)"
fi
if [[ -n "$DOMAIN" ]] && curl -fsS "${TLS_OPT[@]}" -m 10 -o /dev/null "https://$DOMAIN/" 2>/dev/null; then
  ok "https://$DOMAIN/ (화면)"
else
  bad "https://$DOMAIN/ 응답 없음"
fi

if $LOCAL; then
  echo "(--local: 외부 API 점검 생략)"
else
  echo "4. 외부 API (각 1회)"
  if bash infra/scripts/check-public-apis.sh >/dev/null 2>&1; then
    ok "공공데이터포털(check-public-apis.sh)"
  else
    bad "공공데이터포털: bash infra/scripts/check-public-apis.sh 로 자세히 확인"
  fi

  kakao_key="$(env_value KAKAO_REST_API_KEY)"
  # 서울시청 좌표(실제 사용자 위치 아님)
  code="$(curl -s -m 10 -o /dev/null -w '%{http_code}' -H "Authorization: KakaoAK ${kakao_key}" \
    'https://dapi.kakao.com/v2/local/geo/coord2regioncode.json?x=126.978&y=37.5665')"
  [[ "$code" == "200" ]] && ok "Kakao 좌표→지역 변환" || bad "Kakao 좌표→지역 변환 HTTP $code(키·앱 설정 확인)"

  gemini_key="$(env_value GEMINI_API_KEY)"
  code="$(curl -s -m 10 -o /dev/null -w '%{http_code}' -H "x-goog-api-key: ${gemini_key}" \
    'https://generativelanguage.googleapis.com/v1beta/models?pageSize=1')"
  [[ "$code" == "200" ]] && ok "Gemini API" || bad "Gemini API HTTP $code(키 확인)"
fi

echo
if [[ $failures -eq 0 ]]; then echo "모두 정상"; else echo "실패 ${failures}건"; fi
[[ $failures -eq 0 ]]
