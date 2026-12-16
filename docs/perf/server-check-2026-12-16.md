# 운영 서버 점검 결과 (2026-12-16, 배포 전)

- 서버: GCP Compute Engine 서울, `medipath` VM
- 명령: `bash infra/scripts/server-check.sh` (PR #53 버전, 디스크·메모리·파이프라인 점검 포함)
- 결과: **필수 실패 0건 / 선택 경고 1건**
- 비밀값: 스크립트는 키 값을 출력하지 않습니다(형식만 확인). 쉘 프롬프트(계정 이름)는 뺐습니다.

## 요약

| 항목 | 결과 |
|---|---|
| VM 사양 | CPU 4개, 메모리 15,985MiB → **e2-standard-4(16GB) 확인**(SPEC 5.1, `docs/deploy.md`와 일치) |
| 메모리 여유 | 사용 가능 13,094MiB(82%) |
| 디스크 `/` | 49% 사용, 남은 15G(경고 기준 85%) |
| 컨테이너 | 운영 5개 + 파이프라인 3개 모두 running(health check가 있는 것은 healthy) |
| health·화면 | `https://medi-path.duckdns.org/api/health`, `/` 정상 |
| 지도 | 키가 빌드에 들어 있음, Kakao SDK HTTP 200 |
| 외부 API | NMC 병·의원, Kakao 좌표→지역, Gemini 정상. 선택 API 1건 경고(심평원·응급실 병상, T60용, MVP 영향 없음) |

## 컨테이너 메모리 (평상시, docker stats)

| 컨테이너 | 사용 | 상한 | 12/11 로컬 실측(평소 / 최대, MiB) |
|---|---|---|---|
| airflow | 1.189GiB | 3GiB | 1,229 / 2,118 |
| namenode | 292.6MiB | 640MiB | 305 / 376 |
| datanode | 204.3MiB | 512MiB | ~167 / 168 |
| backend | 134.3MiB | 512MiB | 109 / 119 |
| ml-service | 128.1MiB | 1GiB | 100 / 111 |
| postgres | 27.82MiB | 512MiB | 39 / 41 |
| web | 15.16MiB | 128MiB | 13 / 16 |
| redis | 9.082MiB | 96MiB | 5 / 6 |

로컬 실측(`docs/perf/server-memory.md`)과 비슷하고, 모두 상한의 절반 이하입니다. datanode가 로컬보다 조금 높은 것(204 vs 168)은 14일 치 시연 데이터 블록 때문으로 보입니다(추정).

## 디스크
남은 15G는 지금 데이터 크기로는 충분합니다. 이미지 재빌드가 반복되면 빌드 캐시가 쌓이므로, 85%를 넘으면 `server-check.sh`가 정리 명령(`docker image prune -f && docker builder prune -f`)을 안내합니다.

## 원본 출력

```text
1. .env 키 (값은 출력하지 않음)
  OK    DOMAIN 형식 정상
  OK    DJANGO_SECRET_KEY 형식 정상
  OK    POSTGRES_PASSWORD 형식 정상
  OK    GEMINI_API_KEY 형식 정상
  OK    DATA_GO_KR_SERVICE_KEY 형식 정상
  OK    KAKAO_REST_API_KEY 형식 정상
  OK    VITE_KAKAO_MAP_JS_KEY 형식 정상
2. 컨테이너
  OK    web: running 
  OK    backend: running healthy
  OK    ml-service: running healthy
  OK    postgres: running healthy
  OK    redis: running healthy
  OK    namenode: running healthy
  OK    datanode: running 
  OK    airflow: running healthy
  OK    모델 파일 있음(models 볼륨)
3. health
  OK    https://medi-path.duckdns.org/api/health
  OK    https://medi-path.duckdns.org/ (화면)
4. 지도(Kakao 지도 SDK) — 화면의 '지도를 불러오지 못했어요' 원인 찾기
  OK    VITE_KAKAO_MAP_JS_KEY가 .env에 있음
  OK    빌드된 화면(web /srv)에 지도 키가 들어가 있음
  OK    Kakao 지도 SDK 로드 HTTP 200(브라우저에서 계속 안 되면 개발자 도구 콘솔 오류 확인)
5. 외부 API (각 1회)
  OK    공공데이터포털 필수(NMC 병·의원) 정상
  WARN  공공데이터포털 선택 API 1건 실패(심평원·응급실 병상, T60 이후용. MVP 영향 없음)
  OK    Kakao 좌표→지역 변환
  OK    Gemini API
6. 디스크·메모리
  OK    CPU 4개, 메모리 전체 15985MiB, 사용 가능 13094MiB
  OK    디스크 / 49% 사용(남은 15G)
  컨테이너 메모리(이름 사용량 / 상한 CPU):
        medipath-web-1 15.16MiB / 128MiB 0.00%
        medipath-backend-1 134.3MiB / 512MiB 0.03%
        medipath-airflow-1 1.189GiB / 3GiB 9.67%
        medipath-datanode-1 204.3MiB / 512MiB 0.30%
        medipath-namenode-1 292.6MiB / 640MiB 1.08%
        medipath-postgres-1 27.82MiB / 512MiB 0.00%
        medipath-ml-service-1 128.1MiB / 1GiB 0.20%
        medipath-redis-1 9.082MiB / 96MiB 5.82%

필수 실패 0건 / 선택 경고 1건
```
