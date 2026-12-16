# 배포 전 서버 명령 (v1.0.0 12/19, v1.1.0 12/22)

서버의 `~/medipath`에서 위에서부터 한 번씩 실행합니다. 아래 `DC`는 운영 + 파이프라인 compose 명령입니다(`docs/deploy.md` 7·12절).

```bash
cd ~/medipath
DC="docker compose --env-file .env -f infra/docker-compose.prod.yml -f infra/docker-compose.pipeline.yml"
```

## 1. 백업 (지우기 전에 한 번)

```bash
$DC exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > ~/medipath-db-before-release-$(date +%F).sql
$DC exec namenode bash -c 'rm -rf /tmp/medipath && hdfs dfs -get /medipath /tmp/medipath && tar czf - -C /tmp medipath' > ~/medipath-hdfs-before-release-$(date +%F).tgz
ls -lh ~/medipath-*-before-release-*
```

## 2. 새 코드 배포

```bash
git pull && $DC up -d --build
bash infra/scripts/server-check.sh     # 마지막 줄 "필수 실패 0건"
```

## 3. 가짜 데이터(`source=simulated`) 지우기

```bash
$DC exec -T backend python manage.py simulate_consults --clear --days 0
```

- **`--days 0`을 꼭 붙입니다.** 빼면 지운 뒤 5일 치 가짜 데이터를 다시 만듭니다.
- 출력 `cleared simulated rows: N`의 N에는 같이 지워진 피드백·동의 원문 수도 들어 있습니다.

## 4. 배포 전 테스트로 남은 실제 기록(`source=live`) 지우기

시연 리허설·점검(12/16 운영 점검 등)도 `live`로 남아 있습니다. 배포 시각 이전 기록을 먼저 세어 보고 지웁니다. 날짜는 실제 배포일로 바꿉니다.

```bash
$DC exec -T backend python manage.py shell -c "
from datetime import datetime; from zoneinfo import ZoneInfo; from triage.models import ConsultLog as C
q = C.objects.filter(source='live', hour_bucket__lt=datetime(2026, 12, 19, tzinfo=ZoneInfo('Asia/Seoul')))
print('live before launch:', q.count())"
```

숫자가 예상과 맞으면, 같은 명령의 마지막 줄을 `print(q.delete())`로 바꿔 한 번 더 실행합니다. 피드백·동의 원문도 함께 지워집니다.
(DB 외래 키에 ON DELETE가 없어 SQL `DELETE`로 지우면 실패합니다. Django 명령으로 지웁니다.)

## 5. 가짜 데이터로 만든 HDFS 파티션과 리포트

DB에서 지워도 HDFS의 날짜 폴더는 그대로 남습니다. DAG를 그 날짜로 다시 돌려도 **행이 없는 날은 아무것도 쓰지 않아** 덮어써지지 않습니다. 그래서 배포 전에 표를 통째로 지웁니다(1단계 백업이 있습니다).

```bash
$DC exec namenode hdfs dfs -ls /medipath
$DC exec namenode hdfs dfs -rm -r -skipTrash /medipath/consult /medipath/feedback /medipath/opinions /medipath/review /medipath/confirmed_labels /medipath/reports
$DC exec namenode hdfs dfs -ls /medipath      # 빈 목록이면 정상. 다음 날 01:00 실행부터 실제 데이터로 다시 생깁니다
```

- 재학습 DAG는 `confirmed_labels`가 없거나 비어 있으면 참고 지표만 건너뜁니다(실패하지 않음).
- Airflow의 지난 실행 기록(가짜 데이터로 돈 날짜들)은 남아도 동작에 영향이 없습니다. 지우고 싶으면 관리 화면 `https://<OPS_DOMAIN>/airflow/` → DAG `daily_consult_report` → Runs에서 고르고 삭제합니다.
- 저장소의 캡처·리포트 예시(`docs/perf/t54/`)는 가짜 데이터라고 적혀 있으므로 그대로 둡니다.

## 6. `.env` 시연용 값 되돌리기

```bash
grep -E '^(CONFIRMED_INCLUDE_SIMULATED|CONFIRMED_MIN_SAMPLES|CONSULT_HASH_KEY|OPS_PASSWORD_HASH)=' .env | sed 's/=.*/=(값 있음)/'
```

- `CONFIRMED_INCLUDE_SIMULATED`는 `false`여야 합니다(시연 때 `true`로 바꿨다면 되돌림). `CONFIRMED_MIN_SAMPLES`는 기본 200.
- `CONSULT_HASH_KEY`가 `change-me`이면 긴 임의 값으로 바꿉니다: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`. 바꾸면 그 전 기록과 세션 해시가 이어지지 않지만, 3·4단계로 이미 비웠으므로 지금 바꾸는 것이 좋습니다.
- 관리 화면 비밀번호를 시연 때 다른 사람과 같이 썼다면 새로 만듭니다(`docs/deploy.md` 12-2).
- 값을 바꿨으면 `$DC up -d`.

Redis(상담 중 임시 저장)는 30분 TTL이라 따로 비울 것이 없습니다.

## 7. 확인

```bash
$DC ps                                   # hdfs-init 말고 모두 running/healthy
curl -s https://medi-path.duckdns.org/api/health
```

휴대폰 LTE로 `docs/demo/scenarios.md` 1번 문장을 한 번 보내 결과·병원 목록·지도를 확인합니다. 이 확인 기록은 남아도 됩니다(실제 사용과 같은 `live` 1건).
다음 날 아침 리포트(`/medipath/reports/dt=<배포일>/report.md`)의 상담 수가 실제 사용량입니다. LLM 호출 수 확인은 `docs/llm-usage.md`.
