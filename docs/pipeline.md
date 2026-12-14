# 재학습 파이프라인 (Airflow + Spark, T53)

분류 모델을 다시 학습하고 지금 운영 모델과 같은 평가셋으로 비교하는 파이프라인입니다.
**로컬 시연 전용**입니다. 배포 compose(`infra/docker-compose.prod.yml`)에는 없고, 운영 모델을 자동으로 바꾸지 않습니다.

```
ingest ─> build_trainset(Spark) ─> train ─> evaluate ─> promote(조건부) ─> report
```

| 단계 | 하는 일 | 코드 |
|---|---|---|
| ingest | Kaggle 데이터가 없으면 `data/scripts/download.py`로 받고, `Training.csv` sha256을 고정값과 비교합니다. | `pipeline/retrain/ingest.py` |
| build_trainset | PySpark(local 모드)로 CSV → 증상 ID → 라벨 조인 → 중복 제거 → 질환별 개수 확인 → 시드 고정 분할·증강. 단계마다 행 수와 시간을 남기고, 결과가 기존 Python 경로와 **행·해시까지 같은지** 확인합니다(다르면 실패). | `pipeline/retrain/spark_trainset.py` |
| train | 기존 `triage.model.TriageModel`로 학습. 버전 이름 `dropout-YYYY.MM.DD-<run_id 6자>` | `pipeline/retrain/train_step.py` |
| evaluate | group_test·noise_test·short_test에서 새 모델과 현재 `MODEL_VERSION` 모델의 Top-1/Top-3 | `pipeline/retrain/evaluate.py` |
| promote | 규칙을 만족하면 **승격 후보**로 `ml-service/models/registry.json`에 기록만 합니다. | `pipeline/retrain/promote.py` |
| report | `pipeline/out/<run>/report.md` 요약 | `pipeline/retrain/report.py` |

DAG(`pipeline/airflow/dags/retrain_triage.py`)는 위 함수들을 부르기만 합니다. 같은 일을 Airflow 없이 `python -m retrain all`로도 할 수 있습니다.
데이터는 Kaggle 공개 데이터만 씁니다(사용자 입력 문장·AI Hub 데이터 없음).

**승격 후보 규칙(기본)**: 세 평가셋의 Top-3가 현재 모델보다 `PROMOTE_TOLERANCE`(0.0) 넘게 떨어지지 않고, short_test Top-3 ≥ `PROMOTE_MIN_SHORT`(0.90). `.env`에서 바꿉니다.

## 1. 시작

준비: Docker Desktop(메모리 **4 GB 이상** 할당), 저장소 루트의 `.env`(`cp .env.example .env`).
Linux라면 `.env`에 `AIRFLOW_UID=`를 `id -u` 값으로 적습니다(결과 파일 권한). Windows·macOS는 비워 둡니다.

```bash
docker compose --env-file .env -f infra/docker-compose.yml --profile pipeline up -d --build airflow
```

처음 빌드는 이미지(약 4.7 GB)를 받느라 몇 분 걸립니다. `docker compose -f infra/docker-compose.yml ps`에서 `airflow`가 `healthy`가 되면 준비된 것입니다.
현재 모델과 비교하려면 `ml-service/models/dropout-2026.11.0.joblib`이 있어야 합니다. 없으면 evaluate 단계가 같은 데이터·시드로 다시 만들어 비교합니다(보고서에 표시).

## 2. 화면 열기

http://localhost:8080 — **로그인 없이** 열립니다(`AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_ALL_ADMINS=True`, 포트는 `127.0.0.1`에만 열림).
비밀번호를 쓰려면 compose에서 그 줄을 지우고 다시 띄운 뒤, 사용자 `admin`의 비밀번호를 확인합니다.

```bash
docker compose -f infra/docker-compose.yml exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

## 3. DAG 실행

1. 화면의 Dags에서 `retrain_triage`를 엽니다. 처음에는 꺼져(paused) 있습니다.
2. 오른쪽 위 스위치로 켜고 **Trigger**를 누릅니다. 6개 태스크가 차례로 초록색이 되면 끝입니다(이 환경에서 40초).

명령으로도 됩니다.

```bash
docker compose -f infra/docker-compose.yml exec airflow airflow dags unpause retrain_triage
```

```bash
docker compose -f infra/docker-compose.yml exec airflow airflow dags trigger retrain_triage
```

**주간 실행**: 기본은 수동 실행만입니다. `.env`에 `RETRAIN_SCHEDULE=0 3 * * 1`(매주 월 03:00 UTC)을 넣고 다시 띄우면 켜져 있는 동안 매주 돕니다.

## 4. 결과 보기

| 무엇 | 어디 |
|---|---|
| 요약(판정, 새 모델 vs 현재 모델 표, Spark 단계별 행·시간, 셋 해시) | `pipeline/out/<run>/report.md` |
| 지표 원본, 판정 이유 | `pipeline/out/<run>/metrics.json`, `decision.json` |
| Spark/Python 일치 여부 | `pipeline/out/<run>/build.json`의 `parity_with_python` |
| 새 모델 파일 | `ml-service/models/<버전>.joblib` |
| 실행 이력(후보·거절 모두) | `ml-service/models/registry.json` |

`pipeline/out/`과 모델 파일, `registry.json`은 커밋하지 않습니다(gitignore).

## 5. 운영 반영 (사람이 결정)

파이프라인은 `registry.json`에 **후보**로만 남깁니다. 바꾸기로 정했다면 서버에서 다음을 합니다.

1. 모델 파일을 서버 저장소의 `ml-service/models/`로 올립니다(예: `scp`).
2. 서버 `models` 볼륨에 복사합니다(trainer 서비스가 볼륨을 쓰기 가능으로 마운트합니다).

```bash
docker compose --env-file .env -f infra/docker-compose.prod.yml --profile train run --rm -v "$PWD/ml-service/models:/src:ro" --entrypoint cp trainer /src/<버전>.joblib /app/models/
```

3. 서버 `.env`의 `MODEL_VERSION=<버전>`으로 바꾸고 ml-service를 다시 띄웁니다.

```bash
docker compose --env-file .env -f infra/docker-compose.prod.yml up -d ml-service
```

되돌리기: `MODEL_VERSION`을 이전 값으로 바꾸고 같은 명령을 다시 실행합니다. 이전 모델 파일은 볼륨에 그대로 있습니다.

## 6. 끄기

```bash
docker compose --env-file .env -f infra/docker-compose.yml --profile pipeline down
```

Airflow 실행 기록은 `airflow-home` 볼륨에 남습니다. 지우려면 `down -v`를 씁니다(이때 `postgres-data` 등 같은 compose의 다른 볼륨도 지워지니 주의).

## 7. 선택 입력: 사람이 확인한 피드백 (D, 2026-12-11)

서버 파이프라인(`docs/deploy.md` 12절)에서는 `daily_consult_report`가 HDFS `/medipath/confirmed_labels/dt=…`에 **사람이 확인한 결과**만 모읍니다. 4~5점을 준 결과(화면의 권장 진료과)와, 사용자가 고른 "실제로 방문한 진료과"입니다. 모델이 혼자 낸 답이나 앱 사용 의견은 라벨로 쓰지 않습니다.

`retrain_triage`는 `CONFIRMED_LABELS`가 있으면 이 데이터를 읽어 `evaluate` 단계에서 **진료과 일치율**(1순위 질환의 진료과가 확인된 진료과와 같은 비율, 대체 진료과 포함)을 새 모델과 현재 모델 모두 계산하고, `metrics.json`의 `confirmed`와 `report.md`의 "사람이 확인한 피드백" 절에 적습니다.

| 설정 | 기본값 | 뜻 |
|---|---|---|
| `CONFIRMED_LABELS` | 서버: `hdfs://namenode:8020/medipath/confirmed_labels`, 로컬: 없음(끔) | 읽을 위치 |
| `CONFIRMED_MIN_SAMPLES` | 200 | 이보다 적으면 계산하지 않고 이유만 적음 |
| `CONFIRMED_INCLUDE_SIMULATED` | false | 시연용 가짜 데이터(`source=simulated`)도 셀지 |

한계: 라벨이 진료과라서 질환 분류 모델의 **학습 데이터로는 쓰지 않고**, 승격 규칙에도 넣지 않은 참고 지표입니다. 학습에 쓰려면 확인된 질환 라벨이 필요합니다(향후 계획).

## Airflow 없이 (CLI)

```bash
cd pipeline && pip install -r requirements.txt && python -m retrain all
```

Java 17 이상이 필요합니다(PySpark 4.3). 단계별로 `python -m retrain build --run-id <id>`처럼 하나씩 돌릴 수도 있습니다.

## 버전과 출처

| 구성 | 버전 | 출처 |
|---|---|---|
| Airflow | 3.4.0, 이미지 `apache/airflow:3.4.0-python3.12` | https://github.com/apache/airflow/blob/3.4.0/docker-stack-docs/build.rst |
| PySpark | 4.3.0 (Java 17+, 이미지에는 OpenJDK 21) | https://pypi.org/project/pyspark/4.3.0/ |
| 의존성 고정 | Airflow constraints 3.4.0 / Python 3.12 | https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.12.txt |
| standalone 실행 | SQLite, 단일 컨테이너 | https://github.com/apache/airflow/blob/3.4.0/airflow-core/docs/start.rst |
| 로그인 설정 | Simple auth manager | https://github.com/apache/airflow/blob/3.4.0/airflow-core/docs/core-concepts/auth-manager/simple/index.rst |

측정(메모리, 단계별 시간, 캡처): `docs/perf/t53-retrain.md`.
