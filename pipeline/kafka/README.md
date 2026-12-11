# 응급실 병상 스트림 (T60, @ley-21)

국립중앙의료원 응급실 공공데이터를 계속 모아 `GET /api/emergency-rooms`가 읽는 PostgreSQL 표 `emergency_rooms`를 채웁니다.

```
공공데이터 응급실 API ─ er-producer ─▶ Kafka (er-list, er-beds) ─▶ Flink SQL (er_beds.sql) ─▶ PostgreSQL emergency_rooms ─▶ Django API ─▶ Vue
```

| 단계 | 파일 | 하는 일 |
|---|---|---|
| 수집 | `pipeline/kafka/er_producer.py` | 시도 단위로 병상(서울·경기 10분, 그 밖 60분)과 응급실 목록(하루 1번)을 받아 원본 문자열 그대로 보냅니다. 키는 `hpid` |
| 메시지 | Kafka `er-list`, `er-beds` | 수집과 가공을 나눕니다. 단일 노드(KRaft) |
| 가공 | `pipeline/flink/er_beds.sql` | 목록(좌표)과 병상을 `hpid`로 붙이고(병상 없는 곳도 유지), 숫자·Y/N·시각을 정리하고, 음수 병상을 과밀로 표시 |
| 저장 | PostgreSQL `emergency_rooms` | 표는 Django(`backend/hospitals/models.py`)가 만들고, Flink가 `hpid`로 덮어씁니다 |

## 실행 (사람이 로컬에서)

`.env`에 `DATA_GO_KR_SERVICE_KEY`(공공데이터포털 Decoding 키)가 있어야 합니다. 저장소 최상위 폴더에서:

```
docker compose --env-file .env -f infra/docker-compose.yml --profile core --profile pipeline up --build -d \
  kafka er-producer flink-jobmanager flink-taskmanager flink-sql
```

core(backend, postgres 등)도 함께 뜹니다. `flink-sql`은 작업을 한 번 제출하고 끝납니다(이미 돌고 있으면 건너뜀).

## 확인

| 확인 | 명령 |
|---|---|
| 수집 건수 | `docker compose -f infra/docker-compose.yml logs er-producer` 에서 `sido=... op=beds rows=...` |
| Kafka 메시지 | `docker compose -f infra/docker-compose.yml exec kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 --topic er-beds --from-beginning --max-messages 2` |
| Flink 작업 | http://localhost:8081 에서 `er-beds`가 RUNNING |
| DB 건수·최신 시각 | `docker compose -f infra/docker-compose.yml exec postgres psql -U symptom_care -d symptom_care -c "select bed_status, count(*), max(collected_at) from emergency_rooms group by 1"` |
| API | http://localhost:8000/api/emergency-rooms?lat=37.4979&lng=127.0276 |

수집 없이 한 번만 확인하려면(Kafka에 보내지 않고 시도별 건수만 출력):

```
cd pipeline && DATA_GO_KR_SERVICE_KEY=... python -m kafka.er_producer --once --dry
```

## 지켜야 할 것

- 일일 한도: 병상 기능 하루 648회(한도 1,000회). 간격을 줄이면 한도를 넘습니다.
- 키는 로그에 남기지 않습니다. 사용자 좌표는 이 파이프라인에 들어오지 않습니다(병원 좌표만).
- 시각은 Flink에서 UTC로 바꿔 저장합니다(Flink 컨테이너의 JVM 시간대가 UTC여야 함, 공식 이미지 기본값).

## 테스트

```
cd pipeline && pytest kafka/tests flink/tests     # 수집기 + SQL 모양(가벼움)
# SQL 변환을 실제 Flink로 돌려 보기(Python 3.12, Java 17 이상):
pip install apache-flink==2.2.1 && pytest flink/tests
```
