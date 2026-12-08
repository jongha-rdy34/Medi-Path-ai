# ADR 0002: 배포 위치 (공개 URL)

- 상태: **결정됨(2026-12-08, 사용자 결정)**: GCP Compute Engine, 서울(`asia-northeast3`) VM 1대
- 날짜: 2026-12-08
- 관련: `tasks/todo.md` T31, `docs/deploy.md`, `infra/docker-compose.prod.yml`

## 배경

발표(12/24) 전에 휴대폰에서 접속할 수 있는 공개 URL이 필요합니다. 서비스는 docker compose 하나(화면, Django, FastAPI, PostgreSQL)로 이미 돌아가므로, 컨테이너를 그대로 올릴 수 있는 VM 한 대가 가장 단순합니다. 후보는 GCP 크레딧, AWS 프리티어, Oracle Free ARM이었습니다(`tasks/todo.md` T31).

## 결정

| 항목 | 값 |
|---|---|
| 클라우드 | GCP Compute Engine |
| 리전 | `asia-northeast3`(서울): 국내 사용자 지연이 작음 |
| 머신 | `e2-standard-2`(2 vCPU, 8GB): 이미지 빌드와 4개 컨테이너를 한 대에서 |
| OS·디스크 | Ubuntu 24.04 LTS(x86_64), 30GB |
| HTTPS·도메인 | Caddy 자동 HTTPS + 무료 DuckDNS(`<이름>.duckdns.org`) |
| 배포 방식 | 수동(`docs/deploy.md`). CI는 운영 compose 문법만 검사하고 자동 배포는 하지 않음 |

## 결과

- 외부에는 Caddy의 80·443만 열고 backend·ml-service·postgres 포트는 compose 네트워크 안에만 둡니다.
- 분류 모델은 서버에서 한 번 학습해 볼륨에 둡니다(시드 고정이라 같은 모델).
- 쓰지 않을 때는 VM을 중지해 비용을 줄입니다. 외부 IP는 고정 주소로 승격하지 않으면 시작할 때 바뀌므로 DuckDNS를 다시 맞춥니다.
- x86_64라 로컬 개발과 같은 이미지를 그대로 씁니다(ARM 빌드 확인이 필요 없음).
