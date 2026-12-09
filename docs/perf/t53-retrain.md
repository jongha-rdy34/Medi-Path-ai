# T53 재학습 파이프라인 1회 실행 결과 (2026-12-09)

compose `pipeline` 프로필의 `airflow` 컨테이너에서 DAG `retrain_triage`를 수동으로 1회 끝까지 실행했습니다.
실행 방법은 `docs/pipeline.md`에 있습니다.

- 실행: `manual__2026-12-09T09:17:52.724213+00:00`, 6개 태스크 모두 성공, **40.5초**
- 새 모델: `dropout-2026.12.09-983f70` / 비교 대상: `dropout-2026.11.0`(현재 운영 기본값)
- 판정: **승격 후보**(registry에 기록만 하고 운영은 바꾸지 않음)

## 새 모델 vs 현재 모델 (같은 평가셋)

| 평가셋 | 행 | 새 Top-1 | 새 Top-3 | 현재 Top-1 | 현재 Top-3 |
|---|---|---|---|---|---|
| group_test | 41 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| noise_test | 205 | 0.9610 | 0.9951 | 0.9610 | 0.9951 |
| short_test | 317 | 0.8328 | 0.9464 | 0.8328 | 0.9464 |

같은 데이터(sha256 고정)와 같은 시드로 다시 학습했으므로 운영 모델과 지표가 **완전히 같게** 나옵니다. 이것이 재현성 확인이고, 데이터나 학습 코드가 바뀌면 이 표가 달라집니다.
거절 경로는 단위 테스트(`pipeline/tests/test_steps.py`: 개선·경계값·하락·short 하한·허용오차)로 확인하고, 시연에서는 `.env`에 `PROMOTE_MIN_SHORT=0.95`를 넣으면 "승격 안 함"이 나옵니다.

## Spark 단계 (local[2])

| 단계 | 행 | 초 |
|---|---|---|
| read_csv | 4920 | 5.00 |
| to_symptom_ids | 4920 | 2.01 |
| join_labels | 4920 | 2.18 |
| dedupe | 304 | 0.44 |
| per_disease (질환 수) | 41 | 0.34 |
| seeded_sets (fit 행) | 3371 | 0.19 |

나온 셋: train 222, val 41, test 41, fit 3371, noise_test 205, short_test 317.
여섯 셋 모두 기존 Python 경로(`triage.data`)와 행 수·sha256이 같습니다(`build.json`의 `parity_with_python: true`). 테스트 `test_trainset.py`가 합성 데이터로 같은 것을 확인합니다.

## 태스크별 시간

| 태스크 | 초 |
|---|---|
| ingest | 9.2 (데이터가 이미 있어 해시만 확인) |
| build_trainset | 18.6 (Spark 세션 시작 포함) |
| train | 3.9 |
| evaluate | 1.9 |
| promote | 1.7 |
| report | 1.6 |

## 메모리

| 상태 | 컨테이너 메모리 |
|---|---|
| 대기(standalone: scheduler, api-server, dag-processor, triggerer) | 1.43 GiB |
| 실행 중 최대 (cgroup `memory.max_usage_in_bytes`, 페이지 캐시 포함) | **2.27 GiB** |

Docker에 **4 GB 이상**을 할당하면 됩니다. 이미지 크기는 4.7 GB입니다.
같은 작업을 Airflow 없이 CLI(`python -m retrain all`)로 돌리면 19.8초, 자식 프로세스(Spark JVM 포함) 최대 RSS 149 MB였습니다.

## 캡처

| 파일 | 내용 |
|---|---|
| `docs/perf/t53-dag-graph.png` | DAG 그래프(6개 태스크 성공) |
| `docs/perf/t53-runs.png` | 실행 기록(Runs 탭, 성공 1회) |
| `docs/perf/t53-report.png` | 결과 요약(`report.md`를 그대로 렌더링) |

## 이 환경의 제약 (재현할 때 참고)

- 이 측정 환경은 컨테이너 안에서 Debian apt 저장소에 접근할 수 없었습니다. 그래서 이미지를 만들 때 커밋된 `pipeline/airflow/Dockerfile`의 `apt-get install openjdk-21-jre-headless` 대신 **호스트의 OpenJDK 21을 복사한 측정용 Dockerfile**을 썼습니다. 나머지(베이스 이미지, pip 설치, constraints)는 같습니다. 커밋된 Dockerfile의 apt 줄은 일반 네트워크(사용자 PC, CI)에서 확인이 필요합니다.
- Airflow 3.4.0 / Python 3.12.16 / PySpark 4.3.0 / Java 21.0.12 / scikit-learn 1.9.1.
