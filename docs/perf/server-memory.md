# 서버 메모리: 서비스 + 데이터 파이프라인 (T54, 2026-12-11)

운영 compose(`infra/docker-compose.prod.yml`)와 파이프라인(`infra/docker-compose.pipeline.yml`)을 함께 띄우고, 가짜 상담 750건(5일, `simulate_consults`)으로 `daily_consult_report`를 6번 돌리는 동안 `docker stats`를 2초마다 기록했습니다.

- 측정 환경: 4 vCPU, 메모리 16GB(e2-standard-4와 같은 크기). 클라우드 작업 컨테이너 안의 Docker라 VM 실측과 차이가 있을 수 있습니다.
- 이미지: 저장소 Dockerfile 그대로(이 측정 환경의 네트워크 제한 때문에 Airflow 이미지의 Java만 apt 대신 eclipse-temurin 21 JRE를 복사해 빌드. 버전 동일).
- Gemini 키 없이 실행했습니다(LLM 호출 없음). 서비스 쪽 값은 요청이 적을 때 기준입니다.

## 컨테이너별 (MiB)

| 컨테이너 | 평소 | 최대(DAG 실행 중) | 상한 `mem_limit` |
|---|---|---|---|
| web (Caddy) | 13 | 16 | 128 |
| backend (Django, gunicorn 2) | 109 | 119 | 512 |
| ml-service | 100 | 111 | 1024 |
| postgres | 39 | 41 | 512 |
| redis | 5 | 6 | 96 (데이터 64MB 상한) |
| namenode (힙 384m) | 305 | 376 | 640 |
| datanode (힙 256m) | 167 | 168 | 512 |
| airflow (standalone + Spark 드라이버 768m) | 1,229 | 2,118 | 3,072 |
| **합계** | | **2,853** (동시 최대) | 6,496 |

- 상한 합계 6.3GiB로 16GB VM에서 OS·Docker·페이지 캐시에 9GB 이상 남습니다. 테스트(`infra/scripts/tests/test_compose_config.py`)가 상한 합계 12GiB 이하를 확인합니다.
- 상한을 넘은 컨테이너만 재시작되고 다른 컨테이너는 영향을 받지 않습니다. 가장 큰 Airflow는 최대값의 1.45배를 상한으로 두었습니다.
- ml-service 상한(1GiB)은 재학습 후보 모델로 바꿀 때를 대비한 여유입니다.

## DAG 실행 중 서비스 지연

backend 컨테이너 안에서 0.2초 간격 150회씩, 파이프라인이 쉬는 동안과 DAG(`store → report → purge`, Spark 실행)가 도는 동안을 비교했습니다.

| 요청 | 평소 p50 / p95 | DAG 실행 중 p50 / p95 | 오류 |
|---|---|---|---|
| ml-service `/predict` (증상 3개) | 3.1 / 4.3 ms | 3.2 / 5.1 ms | 0 |
| backend `/api/health` | 1.4 / 1.9 ms | 1.5 / 2.1 ms | 0 |

느려지거나 죽은 서비스는 없었습니다. DAG 1회는 약 1~2분(태스크마다 Spark를 새로 띄움, `report`가 약 16초), Airflow 병렬 실행은 2로 묶었습니다(`AIRFLOW__CORE__PARALLELISM`).

## 캡처

- DAG 그래프: `docs/perf/t54/airflow-dag-graph.png`
- DAG 실행 기록: `docs/perf/t54/airflow-runs.png`
- HDFS 날짜 파티션: `docs/perf/t54/hdfs-partitions.png`, 전체 목록 `docs/perf/t54/hdfs-ls.txt`
- 리포트 예시(가짜 데이터): `docs/perf/t54/report-2026-12-10.md`
